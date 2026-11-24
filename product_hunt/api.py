"""The /product-hunt/* endpoint functions (route_glue's route_table calls
them with the schema's loaded kwargs). Every endpoint caches through
cache.cached_call keyed on the validated params.

Paging: every list takes `page`. Where the site pages by cursor, the cursor
is built from the page number (refs.offset_cursor, refs.leaderboard_cursor),
so a caller never carries a cursor. The site publishes a total for some
lists (reviews, customers, comments, a category's or topic's products), the
number of pages for the searches, and only "there is more" for the rest.
A list ends at the last page its schema accepts: the answer on that page
offers no `next` link, so a caller who follows the links never meets a 400.

A leaderboard without a date is the current one in Pacific time, the clock
the site keeps its days on.
"""
from datetime import datetime
from functools import wraps
from zoneinfo import ZoneInfo

import cache
import config
from cache import DontCache
from product_hunt import cache_config as ttl
from product_hunt import fetch, parsers, refs, schemas

SITE_ZONE = ZoneInfo("America/Los_Angeles")


def _today():
    return datetime.now(SITE_ZONE).date()


def cached_call(namespace, data, fn, row_ttl):
    """cache.cached_call for this module's endpoints. A result that is missing a part (the site
    answered errors beside its data, or a record's second call failed) goes to the caller and is
    not stored: the next call asks the site again."""
    def whole_or_uncached(**kwargs):
        fetch.start_call()
        result = fn(**kwargs)
        return DontCache(result) if fetch.is_partial() else result
    return cache.cached_call(namespace, data, whole_or_uncached, row_ttl)


def _within_cap(result, max_page):
    """`result` with its paging ended at `max_page`, the last page the list's schema accepts: that
    page offers no `next`, and `total_pages` counts only the pages a caller can ask for (`count`
    stays the site's total). A copy when anything changes: `result` may be the cached row."""
    paging = result.get("pagination") or {}
    ended = {}
    if (paging.get("total_pages") or 0) > max_page:
        ended["total_pages"] = max_page
    if paging.get("has_next") and paging.get("page", 0) >= max_page:
        ended["has_next"] = False
    return {**result, "pagination": {**paging, **ended}} if ended else result


def _list_of(schema):
    """Decorator of a list endpoint: its answers stop at the last page `schema` accepts."""
    max_page = schemas.max_page_of(schema)

    def wrap(endpoint):
        @wraps(endpoint)
        def listing(**data):
            return _within_cap(endpoint(**data), max_page)
        listing.page_schema = schema
        return listing
    return wrap


# ---- products ------------------------------------------------------------------------

def _products_search(query, page):
    result = parsers.parse_product_search(fetch.fetch_product_search(query, page), page, fetch.SEARCH_PAGE_SIZE)
    return {"query": query, **result}


@_list_of(schemas.ProductSearchSchema)
def products_search(**data):
    """Products matching the words, 10 per page, as the site's search lists them."""
    return cached_call("product_hunt.products_search", data, _products_search, ttl.SEARCH_CACHE)


def _product_details(product):
    return parsers.parse_product(fetch.fetch_product(product))


def product_details(**data):
    """One product: website, social links, rating, followers, categories, awards, what reviewers
    praise and fault, its latest launches and media."""
    return cached_call("product_hunt.product_details", data, _product_details, ttl.PRODUCT_CACHE)


def _product_reviews(product, page, sort, type, rating, query):
    raw = fetch.fetch_reviews(product, page, sort, type, rating, query)
    return parsers.parse_reviews(raw, page, fetch.REVIEW_PAGE_SIZE)


@_list_of(schemas.ProductReviewsSchema)
def product_reviews(**data):
    """A product's reviews with their full text, 10 per page."""
    return cached_call("product_hunt.product_reviews", data, _product_reviews, ttl.REVIEWS_CACHE)


def _product_launches(product, page, sort):
    raw = fetch.fetch_product_launches(product, page, sort)
    return parsers.parse_product_launches(raw, page, fetch.PRODUCT_LAUNCH_PAGE_SIZE)


@_list_of(schemas.ProductLaunchesSchema)
def product_launches(**data):
    """Every launch of a product, 10 per page."""
    return cached_call("product_hunt.product_launches", data, _product_launches, ttl.PRODUCT_LIST_CACHE)


def _product_alternatives(product, page, sort):
    raw = fetch.fetch_alternatives(product, page, sort)
    return parsers.parse_alternatives(raw, page, fetch.ALTERNATIVE_PAGE_SIZE)


@_list_of(schemas.ProductAlternativesSchema)
def product_alternatives(**data):
    """The products the site lists as alternatives to this one, 10 per page, with its own top picks."""
    return cached_call("product_hunt.product_alternatives", data, _product_alternatives, ttl.PRODUCT_LIST_CACHE)


def _product_makers(product, page):
    return parsers.parse_makers(fetch.fetch_makers(product, page), page, fetch.MAKER_PAGE_SIZE)


@_list_of(schemas.ProductMakersSchema)
def product_makers(**data):
    """A product's makers and team, 20 per page."""
    return cached_call("product_hunt.product_makers", data, _product_makers, ttl.PRODUCT_LIST_CACHE)


def _product_awards(product, page):
    return parsers.parse_awards(fetch.fetch_awards(product, page), page, fetch.AWARD_PAGE_SIZE)


@_list_of(schemas.ProductAwardsSchema)
def product_awards(**data):
    """A product's badges (top launch of a day, week, month or year; Golden Kitty awards), 20 per page."""
    return cached_call("product_hunt.product_awards", data, _product_awards, ttl.PRODUCT_LIST_CACHE)


def _product_customers(product, page):
    return parsers.parse_customers(fetch.fetch_customers(product, page), page, fetch.CUSTOMER_PAGE_SIZE)


@_list_of(schemas.ProductCustomersSchema)
def product_customers(**data):
    """The products whose makers say they are built with this one, each with their note, 10 per page."""
    return cached_call("product_hunt.product_customers", data, _product_customers, ttl.PRODUCT_LIST_CACHE)


# ---- launches ------------------------------------------------------------------------

def _launch_details(launch):
    return parsers.parse_launch_details(fetch.fetch_launch(launch))


def launch_details(**data):
    """One launch: votes, ranks, description, topics, makers, hunter, media, links, built-with tools."""
    return cached_call("product_hunt.launch_details", data, _launch_details, ttl.LAUNCH_CACHE)


def _launch_comments(launch, page, sort):
    return parsers.parse_comments(fetch.fetch_comments(launch, page, sort), page, fetch.COMMENT_PAGE_SIZE)


@_list_of(schemas.LaunchCommentsSchema)
def launch_comments(**data):
    """A launch's comment threads, 20 per page, each with its first replies."""
    return cached_call("product_hunt.launch_comments", data, _launch_comments, ttl.COMMENTS_CACHE)


def _comment_replies(comment, page):
    return parsers.parse_replies(fetch.fetch_replies(comment, page), page, fetch.REPLY_PAGE_SIZE)


@_list_of(schemas.CommentRepliesSchema)
def comment_replies(**data):
    """The replies to one comment, 5 per page."""
    return cached_call("product_hunt.comment_replies", data, _comment_replies, ttl.COMMENTS_CACHE)


def _launches_search(query, page, featured_only, topic):
    raw = fetch.fetch_launch_search(query, page, featured_only, [topic] if topic else [])
    result = parsers.parse_launch_search(raw, page, fetch.SEARCH_PAGE_SIZE)
    return {"query": query, "topic": topic, "is_featured_only": bool(featured_only), **result}


@_list_of(schemas.LaunchSearchSchema)
def launches_search(**data):
    """Launches matching the words, 10 per page, with the topics of the matches."""
    return cached_call("product_hunt.launches_search", data, _launches_search, ttl.SEARCH_CACHE)


def _leaderboard(period, when, featured_only, sort, page):
    raw = fetch.fetch_leaderboard(period, when, page, featured_only, by_votes=sort == "votes")
    result = parsers.parse_leaderboard(raw, page, fetch.LEADERBOARD_PAGE_SIZE)
    return {"period": {"type": period, **when}, "is_featured_only": bool(featured_only), "sort": sort, **result}


def _leaderboard_call(period, when, data):
    """One leaderboard page, cached under the period it resolved to (a default date is today's)."""
    key = {"period": period, "when": when, "featured_only": bool(data["featured_only"]), "sort": data["sort"],
           "page": data["page"]}
    return cached_call("product_hunt.leaderboard", key, _leaderboard, ttl.LEADERBOARD_CACHE)


@_list_of(schemas.DailyLeaderboardSchema)
def leaderboard_daily(**data):
    """The launches of one day in the site's ranking, 17 per page."""
    day = datetime.strptime(data["date"], "%Y-%m-%d").date() if data.get("date") else _today()
    result = _leaderboard_call("daily", {"year": day.year, "month": day.month, "day": day.day}, data)
    return {**result, "period": {"type": "daily", "date": day.isoformat(), **result["period"]}}


@_list_of(schemas.WeeklyLeaderboardSchema)
def leaderboard_weekly(**data):
    """The launches of one ISO week in the site's ranking, 17 per page."""
    year, week, _ = _today().isocalendar()
    return _leaderboard_call("weekly", {"year": data.get("year") or year, "week": data.get("week") or week}, data)


@_list_of(schemas.MonthlyLeaderboardSchema)
def leaderboard_monthly(**data):
    """The launches of one month in the site's ranking, 17 per page."""
    today = _today()
    return _leaderboard_call("monthly", {"year": data.get("year") or today.year,
                                         "month": data.get("month") or today.month}, data)


@_list_of(schemas.YearlyLeaderboardSchema)
def leaderboard_yearly(**data):
    """The launches of one year in the site's ranking, 17 per page."""
    return _leaderboard_call("yearly", {"year": data.get("year") or _today().year}, data)


# ---- categories and topics -----------------------------------------------------------

def _categories_list():
    categories = parsers.parse_categories(fetch.fetch_categories())
    return {"count": len(categories), "categories": categories}


def categories_list(**data):
    """Every top category with its subcategories."""
    return cached_call("product_hunt.categories_list", data, _categories_list, ttl.DIRECTORY_CACHE)


def _category_products(category, page, sort, featured_only, tags):
    raw = fetch.fetch_category_products(category, page, sort, featured_only, tags)
    result = parsers.parse_category_products(raw, page, fetch.CATEGORY_PAGE_SIZE)
    return {"is_featured_only": bool(featured_only), "sort": sort, "tags": tags or [], **result}


@_list_of(schemas.CategoryProductsSchema)
def category_products(**data):
    """The products of a category, 15 per page."""
    data["tags"] = sorted({tag.lower() for tag in data.get("tags") or []}) or None
    return cached_call("product_hunt.category_products", data, _category_products, ttl.LISTING_CACHE)


def _topics_list(query, page):
    result = parsers.parse_topics(fetch.fetch_topics(page, query), page, fetch.TOPIC_LIST_PAGE_SIZE)
    return {"query": query, **result}


@_list_of(schemas.TopicsListSchema)
def topics_list(**data):
    """The site's topics A to Z, or the ones whose name has the words, 20 per page."""
    return cached_call("product_hunt.topics_list", data, _topics_list, ttl.DIRECTORY_CACHE)


def _topic_products(topic, page, sort, featured_only):
    raw = fetch.fetch_topic_products(topic, page, sort, featured_only)
    result = parsers.parse_topic_products(raw, page, fetch.TOPIC_PAGE_SIZE)
    public_sort = next((name for name, token in refs.TOPIC_SORTS.items() if token == sort), sort)
    return {"is_featured_only": bool(featured_only), "sort": public_sort, **result}


@_list_of(schemas.TopicProductsSchema)
def topic_products(**data):
    """The products of a topic, 15 per page."""
    return cached_call("product_hunt.topic_products", data, _topic_products, ttl.LISTING_CACHE)


# ---- users ---------------------------------------------------------------------------

def _users_search(query, page):
    result = parsers.parse_user_search(fetch.fetch_user_search(query, page), page, fetch.SEARCH_PAGE_SIZE)
    return {"query": query, **result}


@_list_of(schemas.UserSearchSchema)
def users_search(**data):
    """Members matching the words, 10 per page."""
    return cached_call("product_hunt.users_search", data, _users_search, ttl.USER_CACHE)


def _user_details(username, data_only=False):
    user = parsers.parse_user_details(fetch.fetch_user(username))
    if not data_only:
        # In the profile's data, not in what the profile page shows a visitor.
        user["joined_at"] = None
        user["streak_days"] = None
    return user


def user_details(**data):
    """One member's profile: headline, about, links, counts, badges, the products they make and
    their recent upvotes."""
    # The switch is part of the key: a row written while it was on is not served once it is off.
    data["data_only"] = bool(getattr(config, "PRODUCT_HUNT_SHOW_PROFILE_DATA_ONLY", False))
    return cached_call("product_hunt.user_details", data, _user_details, ttl.USER_CACHE)


def _user_launches(username, page):
    result = parsers.parse_user_launches(fetch.fetch_user_launches(username, page), page, fetch.USER_LAUNCH_PAGE_SIZE)
    return {"user": {"username": username, "link": refs.user_link(username)}, **result}


@_list_of(schemas.UserLaunchesSchema)
def user_launches(**data):
    """The launches a member hunted, newest first, 20 per page."""
    return cached_call("product_hunt.user_launches", data, _user_launches, ttl.USER_CACHE)
