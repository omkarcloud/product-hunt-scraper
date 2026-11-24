"""Product Hunt transport: plain curl_cffi on the GraphQL calls the site's own
pages make. No browser, no login, no cookie, no token.

The site (www.producthunt.com, behind Cloudflare) renders every page from
ONE endpoint, /frontend/graphql, with operations whose text sits in its
scripts (queries.py, operations.json). A call goes out as the site's Apollo
client sends it: a GET with the operation's hash only, and when the server
answers PersistedQueryNotFound, a POST with the text added.

Egress (pod probes 2026-11-21, table in the config notes): Cloudflare judges
the ADDRESS, not the request. The server's own address and the gateway exit
are challenged on every call (HTTP 403 "Just a moment..."); about two fresh
datacenter addresses in three pass and nearly every residential one does.
An address that passes keeps passing and one that is refused stays refused
(25 of 25 or 0 of 25 on one session), so:
  * one session per thread on config.PRODUCT_HUNT_EXIT (datacenter);
  * a refused call drops the session, and the thread rides
    config.PRODUCT_HUNT_FALLBACK_EXIT (a US residential exit) for
    config.PRODUCT_HUNT_BLOCK_HOLD_S, then goes back to the datacenter exit;
  * every retryable failure drops the session, so the retry rides a fresh
    address.
The site's HTML pages are challenged on every exit; nothing here asks for one.

What the transport depends on (all measured 2026-11-21):
  * errors come with HTTP 200, in the answer's `errors` list;
  * an unknown product / launch / user / category / topic / comment answers
    `data.<record>: null`, no error;
  * a search page past 1,000 answers "This request could not be processed";
  * a selection that weighs more than 500,000 is refused ("Query has
    complexity of …"): 38 reviews a page is the most that passes;
  * no rate limit met: 150 calls back to back on one session all answered.

Failure taxonomy (scraper_errors, mapped to HTTP by route_glue):
  ProductHuntUpstreamError  transport failure / 5xx / unparseable    — retryable
  ProductHuntBlocked        403 / 429 / a Cloudflare challenge page  — retryable
  ProductHuntBadRequest     the site refused a value                 — never retried
  ProductHuntNotFound       unknown record                           — never retried
"""
import os
import sys
import threading
import time

# Allow direct execution (python product_hunt/fetch.py): flat imports
# resolve like under the server. Idempotent when imported normally.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import egress
import fastjson
from scraper_errors import BadRequest, Blocked, NotFound, UpstreamError
from scraper_utils import pages, retry, sessions
from product_hunt import queries, refs
from product_hunt.refs import SITE

IMPERSONATE = "chrome"
# Answers take 0.3-2 s (the forum-sized ones 4 s).
TIMEOUT = 30

GRAPHQL_URL = SITE + queries.GRAPHQL_PATH

# The page sizes the scraper asks for. Each is the site's own page size, or the
# largest the call was seen to serve (noted).
SEARCH_PAGE_SIZE = 10        # written into the search operations' text
MAX_SEARCH_PAGES = 1000      # page 1,001 of any search: "This request could not be processed"
REVIEW_PAGE_SIZE = 10        # the reviews tab's own; 38 is the most the complexity cap lets through
PRODUCT_LAUNCH_PAGE_SIZE = 10
ALTERNATIVE_PAGE_SIZE = 10   # the site serves 20 at most
MAKER_PAGE_SIZE = 20
AWARD_PAGE_SIZE = 20
CUSTOMER_PAGE_SIZE = 10      # the site serves 100 at most
COMMENT_PAGE_SIZE = 20       # threads per page: the most the site serves (its page asks for 7)
REPLY_PAGE_SIZE = 5
LEADERBOARD_PAGE_SIZE = 17   # a leaderboard page is 20 rows: 17 launches and 3 ad slots
CATEGORY_LIST_PAGE_SIZE = 20
CATEGORY_PAGE_SIZE = 15      # the site serves 20 at most
TOPIC_LIST_PAGE_SIZE = 20
TOPIC_PAGE_SIZE = 15         # the site serves 20 at most
USER_LAUNCH_PAGE_SIZE = 20

# The headers of the page's own GET to /frontend/graphql. The session sets
# user-agent, the client hints, accept-language and accept-encoding itself.
API_HEADERS = {
    "accept": "application/graphql-response+json,application/json;q=0.9",
    "cache-control": "no-cache",
    "content-type": "application/json",
    "pragma": "no-cache",
    "priority": "u=1, i",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "x-ph-referer": "",
    # The browser's time zone. The exits are in the US; the answers do not change with it.
    "x-ph-timezone": "America/New_York",
    "x-requested-with": "XMLHttpRequest",
}
# The page's POST carries the same, plus its origin.
POST_HEADERS = {**API_HEADERS, "origin": SITE}


class ProductHuntUpstreamError(UpstreamError):
    """Transport failure, 5xx, or an answer that is not the expected JSON — retryable."""


class ProductHuntBlocked(ProductHuntUpstreamError, Blocked):
    """403 / 429 or a Cloudflare challenge page: the exit's address is refused — retried on another."""


class ProductHuntBadRequest(BadRequest):
    """The site refused a value — never retried."""


class ProductHuntNotFound(NotFound):
    """No such product / launch / user / category / topic / comment — never retried."""


# ---- sessions ------------------------------------------------------------------------

# One curl session per worker thread (a curl handle must not be shared across
# threads). Nothing else lives here: the site needs no cookie and no token.
_local = threading.local()


def _exit():
    """The exit this thread's next session rides: the fallback while its hold runs."""
    fallback = getattr(config, "PRODUCT_HUNT_FALLBACK_EXIT", None)
    if fallback and getattr(_local, "hold_until", 0) > time.monotonic():
        return fallback
    return config.PRODUCT_HUNT_EXIT


def _hold():
    """This thread's call was refused: its next sessions ride the fallback exit."""
    if getattr(config, "PRODUCT_HUNT_FALLBACK_EXIT", None):
        _local.hold_until = time.monotonic() + config.PRODUCT_HUNT_BLOCK_HOLD_S


def _session():
    sess = getattr(_local, "session", None)
    exit = _exit()
    if sess is not None and getattr(_local, "session_exit", None) != exit:
        _drop_session()                  # a hold began or ended: change exits
        sess = None
    if sess is None:
        sess = _local.session = egress.exit_session(exit, impersonate=IMPERSONATE)
        _local.session_exit = exit
    return sess


def _drop_session():
    """Close the thread's session so the retry rides a fresh address."""
    sessions.drop(_local)


def _on_failure(error):
    if isinstance(error, ProductHuntBlocked):
        _hold()
    _drop_session()
    print(f"product-hunt: attempt failed: {error}")


def _retrying(fn):
    """fn() under the shared retry policy: ProductHuntUpstreamError only
    (Blocked included), each retry on a fresh session; BadRequest and
    NotFound surface at once."""
    return retry.run(fn, config, ProductHuntUpstreamError, _on_failure)


def _send(method, url, label, headers, body=None):
    """One request -> the response. A transport failure is retryable; a
    challenge page (whatever its status), a 403 and a 429 are Blocked."""
    try:
        resp = _session().request(method, url, headers=headers, data=body, timeout=TIMEOUT, allow_redirects=False)
    except Exception as e:
        raise ProductHuntUpstreamError(f"{label}: request failed: {type(e).__name__}: {e}")
    status = resp.status_code
    if status in (403, 429) or pages.is_challenged(status, resp.headers, resp.text if status >= 400 else ""):
        raise ProductHuntBlocked(f"HTTP {status} for {label}")
    if status != 200:
        raise ProductHuntUpstreamError(f"HTTP {status} for {label}")
    return resp


# ---- GraphQL -------------------------------------------------------------------------

def _answer(resp, label):
    try:
        answer = fastjson.loads(resp.content)
    except ValueError:
        raise ProductHuntUpstreamError(f"{label}: HTTP {resp.status_code}, not JSON: {resp.text[:120]!r}")
    if not isinstance(answer, dict):
        raise ProductHuntUpstreamError(f"{label}: the answer is not a JSON object")
    return answer


def _messages(answer):
    errors = answer.get("errors")
    return [str(error.get("message") or "") for error in errors if isinstance(error, dict)] if isinstance(errors, list) else []


def error_of(messages, label):
    """The messages of the site's `errors` list -> the exception to raise."""
    message = (messages[0] if messages else "") or "GraphQL error"
    if (message.startswith("Variable $") or message.startswith("Query has complexity")
            or message == "This request could not be processed"):
        # A value the site refuses: asking again changes nothing.
        return ProductHuntBadRequest(f"Product Hunt refused this request: {message[:200]}")
    return ProductHuntUpstreamError(f"{label}: {message[:200]}")


def start_call():
    """An endpoint's call starts on this thread: no part of its answer is missing yet."""
    _local.partial = False


def is_partial():
    """True when a part of this thread's call did not come (an answer with errors beside its
    data, a tab that failed): the result is for the caller, not for the cache."""
    return bool(getattr(_local, "partial", False))


def data_of(answer, label):
    """The answer's `data`. An answer with errors and no data raises; one
    with both is used as far as it goes (a partial answer gives a partial result)."""
    messages = _messages(answer)
    data = answer.get("data")
    _local.errors = answer.get("errors") if messages else None
    if not isinstance(data, dict) or not data:
        raise error_of(messages, label) if messages else ProductHuntUpstreamError(f"{label}: the answer carries no data")
    if messages:
        print(f"product-hunt: {label}: partial answer: {messages[0][:160]}")
        _local.partial = True
    return data


def graphql(name, changed, label, referer=None):
    """Operation `name` with the page's variables and `changed` laid over
    them -> the answer's `data`. Sent as the site's client sends it: a GET
    with the hash only, then a POST with the text when the server does not
    know the hash."""
    sent = queries.variables(name, changed)
    referer = referer or SITE + "/"

    def once():
        answer = _answer(_send("GET", f"{GRAPHQL_URL}?{queries.get_query(name, sent)}", label,
                               {**API_HEADERS, "referer": referer}), label)
        if queries.NOT_REGISTERED in _messages(answer):
            answer = _answer(_send("POST", GRAPHQL_URL, label, {**POST_HEADERS, "referer": referer},
                                   queries.post_body(name, sent).encode("utf-8")), label)
        return data_of(answer, label)
    return _retrying(once)


def _failed(key):
    """The messages of the last answer's errors that sit under its field `key` (an error's
    `path` starts with the field; one without a path counts for every field)."""
    errors = getattr(_local, "errors", None) or []
    return [str(error.get("message") or "") for error in errors if isinstance(error, dict)
            and (not isinstance(error.get("path"), list) or not error["path"] or error["path"][0] == key)]


def _record(data, key, label):
    """data[key], the record an operation is about; a null one is an unknown record, unless the
    answer's errors say the site failed to read it."""
    record = data.get(key)
    if not isinstance(record, dict):
        failed = _failed(key)
        if failed:
            raise error_of(failed, label)
        raise ProductHuntNotFound(f"{label} not found")
    return record


# ---- products ------------------------------------------------------------------------

def fetch_product_search(query, page=1):
    """One page of the product search -> the raw `productSearch` connection."""
    data = graphql("SearchResultsProducts", {"query": query, "page": page}, f"product search page {page}",
                   f"{SITE}/search")
    return data.get("productSearch") or {}


def fetch_product(product):
    """One product -> {"layout": the raw Product of the page's frame (the
    record itself), "about": the raw Product of its first tab (media, recent
    launches, forum threads) or None}. Raises ProductHuntNotFound."""
    referer = refs.product_link(product)
    label = f"product {product}"
    layout = _record(graphql("ProductsPageLayout", {"slug": product}, label, referer), "product", label)
    try:
        about = graphql("ProductAboutPage", {"productSlug": layout.get("slug") or product}, label, referer)
        about = ((about.get("product") or {}).get("pageVariant") or {}).get("product")
    except (ProductHuntUpstreamError, ProductHuntBadRequest) as e:
        # The record is in hand: the tab only adds media and recent activity.
        print(f"product-hunt: {label}: the about tab failed: {e}")
        about = None
        _local.partial = True
    return {"layout": layout, "about": about if isinstance(about, dict) else None}


def fetch_reviews(product, page=1, sort="informative", review_type="all", rating=None, query=None):
    """One page of a product's reviews -> the raw Product (detailedReviews inside)."""
    label = f"reviews of {product}"
    changed = {"slug": product, "reviewsLimit": REVIEW_PAGE_SIZE, "reviewsPage": page, "reviewsOrder": sort,
               "reviewsFilter": review_type, "rating": rating, "query": query}
    data = graphql("DetailedReviewsFeedQuery", changed, label, f"{refs.product_link(product)}/reviews")
    return _record(data, "product", f"product {product}")


def fetch_product_launches(product, page=1, sort="DATE"):
    """One page of a product's launches -> the raw Product (posts inside)."""
    changed = {"slug": product, "order": sort, "cursor": refs.offset_cursor(page, PRODUCT_LAUNCH_PAGE_SIZE)}
    data = graphql("ProductPageLaunches", changed, f"launches of {product}", f"{refs.product_link(product)}/launches")
    return _record(data, "product", f"product {product}")


def fetch_alternatives(product, page=1, sort="most_relevant", tags=None):
    """One page of a product's alternatives -> the raw Product (alternatives inside)."""
    changed = {"slug": product, "order": sort, "tags": tags or None, "first": ALTERNATIVE_PAGE_SIZE,
               "cursor": refs.offset_cursor(page, ALTERNATIVE_PAGE_SIZE)}
    data = graphql("ProductAlternativesPage", changed, f"alternatives of {product}",
                   f"{refs.product_link(product)}/alternatives")
    return _record(data, "product", f"product {product}")


def fetch_makers(product, page=1):
    """One page of a product's team -> the raw Product (makers inside)."""
    changed = {"slug": product, "cursor": refs.offset_cursor(page, MAKER_PAGE_SIZE)}
    data = graphql("ProductPageMakers", changed, f"makers of {product}", f"{refs.product_link(product)}/makers")
    return _record(data, "product", f"product {product}")


def fetch_awards(product, page=1):
    """One page of a product's badges -> the raw Product (badges inside)."""
    changed = {"slug": product, "cursor": refs.offset_cursor(page, AWARD_PAGE_SIZE)}
    data = graphql("ProductPageAwards", changed, f"awards of {product}", f"{refs.product_link(product)}/awards")
    return _record(data, "product", f"product {product}")


def fetch_customers(product, page=1):
    """One page of the products that say they use this one -> the raw Product (detailedReviews inside)."""
    changed = {"slug": product, "page": page, "pageSize": CUSTOMER_PAGE_SIZE}
    data = graphql("ProductCustomersPage", changed, f"customers of {product}",
                   f"{refs.product_link(product)}/customers")
    return _record(data, "product", f"product {product}")


# ---- launches ------------------------------------------------------------------------

def fetch_launch(launch):
    """One launch -> the raw Post. Raises ProductHuntNotFound."""
    label = f"launch {launch}"
    return _record(graphql("PostPage", {"slug": launch}, label, refs.launch_link(launch)), "post", label)


def fetch_comments(launch, page=1, sort="VOTES"):
    """One page of a launch's comment threads -> the raw Post (threads inside)."""
    changed = {"slug": launch, "order": sort, "commentsListSubjectThreadsPage": page,
               "commentsListSubjectThreadsLimit": COMMENT_PAGE_SIZE}
    data = graphql("PostPageComments", changed, f"comments of {launch}", refs.launch_link(launch))
    return _record(data, "post", f"launch {launch}")


def fetch_replies(comment, page=1):
    """One page of a comment's replies -> the raw Comment (replies inside)."""
    changed = {"commentsThreadId": comment, "commentsThreadRepliesCursor": refs.offset_cursor(page, REPLY_PAGE_SIZE) or ""}
    label = f"comment {comment}"
    return _record(graphql("CommentsThread", changed, label), "comment", label)


def fetch_launch_search(query, page=1, featured=True, topics=None):
    """One page of the launch search -> the raw `postSearch` connection."""
    changed = {"query": query, "page": page, "featured": bool(featured), "topics": topics or []}
    data = graphql("SearchResultsLaunches", changed, f"launch search page {page}", f"{SITE}/search/launches")
    return data.get("postSearch") or {}


_LEADERBOARDS = {
    "daily": ("LeaderboardDailyPage", "DAILY_RANK"),
    "weekly": ("LeaderboardWeeklyPage", "WEEKLY_RANK"),
    "monthly": ("LeaderboardMonthlyPage", "MONTHLY_RANK"),
    "yearly": ("LeaderboardYearlyPage", "YEARLY_RANK"),
}


def fetch_leaderboard(period, when, page=1, featured=True, by_votes=False):
    """One page of a leaderboard -> the raw `homefeedItems` connection (launches with ad rows between them).
    `when` is the period's own variables: {year, month, day} / {year, week} / {year, month} / {year}."""
    name, rank_order = _LEADERBOARDS[period]
    changed = {**when, "featured": bool(featured), "order": "VOTES" if by_votes else rank_order,
               "cursor": refs.leaderboard_cursor(page, LEADERBOARD_PAGE_SIZE)}
    path = "/".join(str(when[key]) for key in ("year", "month", "week", "day") if key in when)
    data = graphql(name, changed, f"{period} leaderboard {path}", f"{SITE}/leaderboard/{period}/{path}")
    return data.get("homefeedItems") or {}


# ---- categories and topics -----------------------------------------------------------

def fetch_categories():
    """Every top category with its subcategories -> the raw ProductCategory nodes (the list is 2 pages)."""
    nodes, page = [], 1
    while page <= 10:
        data = graphql("ProductCategoriesPage", {"cursor": refs.offset_cursor(page, CATEGORY_LIST_PAGE_SIZE)},
                       f"categories page {page}", f"{SITE}/categories")
        connection = data.get("productCategories") or {}
        edges = connection.get("edges") or []
        nodes.extend(edge.get("node") for edge in edges if isinstance(edge, dict) and isinstance(edge.get("node"), dict))
        if not edges or not (connection.get("pageInfo") or {}).get("hasNextPage"):
            break
        page += 1
    return nodes


def fetch_category_products(category, page=1, sort="highest_rated", featured_only=True, tags=None):
    """One page of a category's products -> the raw ProductCategory (products inside)."""
    changed = {"slug": category, "page": page, "order": sort, "tags": tags or None}
    if not featured_only:
        # The page leaves the variable out for "featured only" and sends false for "all". A null
        # is not the same as leaving it out: the site reads it as false (measured 2026-11-23).
        changed["featuredOnly"] = False
    label = f"category {category}"
    return _record(graphql("CategoryPageListQuery", changed, label, refs.category_link(category)),
                   "productCategory", label)


def fetch_topics(page=1, query=None):
    """One page of the topic list -> the raw `topics` connection."""
    changed = {"query": query, "cursor": refs.offset_cursor(page, TOPIC_LIST_PAGE_SIZE)}
    data = graphql("TopicsIndexPage", changed, f"topics page {page}", f"{SITE}/topics")
    return data.get("topics") or {}


def fetch_topic_products(topic, page=1, sort="highest_rated", featured_only=True):
    """One page of a topic's products -> the raw Topic (products inside)."""
    changed = {"slug": topic, "page": page, "order": sort, "featuredOnly": bool(featured_only)}
    label = f"topic {topic}"
    return _record(graphql("TopicPageQuery", changed, label, refs.topic_link(topic)), "topic", label)


# ---- users ---------------------------------------------------------------------------

def fetch_user_search(query, page=1):
    """One page of the user search -> the raw `userSearch` connection."""
    data = graphql("SearchResultsUsers", {"query": query, "page": page}, f"user search page {page}",
                   f"{SITE}/search/users")
    return data.get("userSearch") or {}


def fetch_user(username):
    """One profile -> {"layout": the raw User of the page's frame, "about":
    the raw User of its first tab or None}. Raises ProductHuntNotFound."""
    referer = refs.user_link(username)
    label = f"user {username}"
    layout = _record(graphql("ProfileLayoutQuery", {"username": username}, label, referer), "profile", label)
    try:
        about = graphql("ProfileAboutPage", {"username": username}, label, referer).get("profile")
    except (ProductHuntUpstreamError, ProductHuntBadRequest) as e:
        print(f"product-hunt: {label}: the about tab failed: {e}")
        about = None
        _local.partial = True
    return {"layout": layout, "about": about if isinstance(about, dict) else None}


def fetch_user_launches(username, page=1):
    """One page of the launches a user hunted -> the raw User (submittedPosts inside)."""
    changed = {"username": username, "query": "", "cursor": refs.offset_cursor(page, USER_LAUNCH_PAGE_SIZE)}
    label = f"user {username}"
    return _record(graphql("ProfileHuntedPage", changed, label, f"{refs.user_link(username)}/submitted"),
                   "profile", label)
