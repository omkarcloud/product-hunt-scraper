"""Offline tests for the Product Hunt transport: how an operation is sent, what its answer is read as, and
which exit a thread rides after a refusal. No network: the session is a fake."""
import json
import os
from urllib.parse import parse_qs, urlsplit

import pytest

from product_hunt import fetch, queries, refs
from scraper_utils.testing import hosted_only

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def raw(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


class Response:
    def __init__(self, text, status=200, headers=None):
        self.text, self.status_code, self.headers = text, status, headers or {}
        self.content = text.encode("utf-8")


class Session:
    """Answers each request with the next of `answers`; keeps what was sent."""

    def __init__(self, answers):
        self.answers, self.sent = list(answers), []

    def request(self, method, url, headers=None, data=None, **kwargs):
        self.sent.append({"method": method, "url": url, "headers": headers, "data": data})
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def close(self):
        pass


@pytest.fixture
def site(monkeypatch):
    """fetch on fake sessions: `site(answers)` returns the list of sessions it handed out."""
    made = []

    def install(answers):
        pending = list(answers)

        def exit_session(exit, impersonate="chrome"):
            session = Session([])
            session.answers = pending          # every session draws from the same line of answers
            session.exit = exit
            made.append(session)
            return session
        monkeypatch.setattr(fetch.egress, "exit_session", exit_session)
        return made
    fetch._drop_session()
    fetch._local.hold_until = 0
    monkeypatch.setattr(fetch.config, "RETRY_BACKOFF", 0)
    yield install
    fetch._drop_session()
    fetch._local.hold_until = 0


# ---- the operations ------------------------------------------------------------------

def test_every_operation_carries_the_hash_of_its_text():
    assert len(queries.OPERATIONS) == 25
    for name, operation in queries.OPERATIONS.items():
        assert queries.sha256_of(operation["text"]) == operation["sha256"], name
        assert operation["text"].startswith(f"query {name}"), name


def test_the_get_link_is_the_one_the_page_sent():
    # samples/calls/p11-07 (2026-11-21): the launch page's own GET for PostPage.
    query = queries.get_query("PostPage", queries.variables("PostPage", {"slug": "notion-custom-agents"}))
    assert query == ("operationName=PostPage&variables=%7B%22slug%22%3A%22notion-custom-agents%22%7D&extensions="
                     "%7B%22clientLibrary%22%3A%7B%22name%22%3A%22%40apollo%2Fclient%22%2C%22version%22%3A%224.3.6%22%7D"
                     "%2C%22persistedQuery%22%3A%7B%22version%22%3A1%2C%22sha256Hash%22%3A%22"
                     "861ca5e48f17bf1d1db6eccff0332d3311b22eab798cfe17b702481670205731%22%7D%7D")


def test_variables_keep_the_pages_own_and_take_the_callers():
    sent = queries.variables("LeaderboardDailyPage", {"year": 2026, "month": 11, "day": 20, "cursor": None})
    assert sent == {"featured": True, "year": 2026, "month": 11, "day": 20, "order": "DAILY_RANK", "cursor": None}


def test_a_known_hash_is_one_get(site):
    sessions = site([Response(raw("product_notion_layout.json"))])
    data = fetch.graphql("ProductsPageLayout", {"slug": "notion"}, "product notion")
    assert data["product"]["name"] == "Notion"
    sent = sessions[0].sent
    assert len(sent) == 1 and sent[0]["method"] == "GET" and sent[0]["data"] is None
    query = parse_qs(urlsplit(sent[0]["url"]).query)
    assert query["operationName"] == ["ProductsPageLayout"]
    assert json.loads(query["variables"][0]) == {"slug": "notion", "includeAlternatives": True, "launchSlug": None}
    assert "query" not in query
    assert sent[0]["headers"]["x-requested-with"] == "XMLHttpRequest" and "origin" not in sent[0]["headers"]
    assert "accept-language" not in sent[0]["headers"] and "user-agent" not in sent[0]["headers"]


def test_an_unknown_hash_is_sent_again_with_the_text(site):
    sessions = site([Response('{"errors":[{"message":"PersistedQueryNotFound"}]}'),
                     Response(raw("product_notion_layout.json"))])
    data = fetch.graphql("ProductsPageLayout", {"slug": "notion"}, "product notion")
    assert data["product"]["slug"] == "notion"
    get, post = sessions[0].sent
    assert (get["method"], post["method"]) == ("GET", "POST") and post["url"] == fetch.GRAPHQL_URL
    body = json.loads(post["data"])
    assert body["query"] == queries.OPERATIONS["ProductsPageLayout"]["text"]
    assert body["extensions"]["persistedQuery"]["sha256Hash"] == queries.OPERATIONS["ProductsPageLayout"]["sha256"]
    assert body["variables"]["slug"] == "notion" and post["headers"]["origin"] == refs.SITE


# ---- reading an answer ---------------------------------------------------------------

@pytest.mark.parametrize("fixture, call, args", [
    ("product_not_found.json", fetch.fetch_product, ("zzz",)),
    ("reviews_not_found.json", fetch.fetch_reviews, ("zzz",)),
    ("launch_not_found.json", fetch.fetch_launch, ("zzz",)),
    ("replies_not_found.json", fetch.fetch_replies, ("99999999999",)),
    ("category_not_found.json", fetch.fetch_category_products, ("zzz",)),
    ("topic_not_found.json", fetch.fetch_topic_products, ("zzz",)),
    ("user_not_found.json", fetch.fetch_user_launches, ("zzz",)),
])
def test_a_null_record_is_not_found_and_is_not_retried(site, fixture, call, args):
    sessions = site([Response(raw(fixture))])
    with pytest.raises(fetch.ProductHuntNotFound) as error:
        call(*args)
    assert "not found" in str(error.value) and len(sessions[0].sent) == 1


@pytest.mark.parametrize("fixture", ["search_error_past_window.json", "error_complexity.json"])
def test_a_refused_value_is_a_bad_request(site, fixture):
    sessions = site([Response(raw(fixture))])
    with pytest.raises(fetch.ProductHuntBadRequest):
        fetch.fetch_product_search("notion", 1001)
    assert len(sessions[0].sent) == 1


def test_error_of():
    assert isinstance(fetch.error_of(["Variable $order of type PostsOrder was provided invalid value"], "x"),
                      fetch.ProductHuntBadRequest)
    assert isinstance(fetch.error_of(["Internal server error"], "x"), fetch.ProductHuntUpstreamError)
    assert not isinstance(fetch.error_of(["Internal server error"], "x"), fetch.ProductHuntBlocked)


def test_a_partial_answer_is_used(site):
    site([Response('{"data":{"productSearch":{"edges":[]}},"errors":[{"message":"one field failed"}]}')])
    fetch.start_call()
    assert fetch.fetch_product_search("notion") == {"edges": []}
    assert fetch.is_partial()                                 # for the caller, not for the cache


def test_a_whole_answer_is_not_partial(site):
    site([Response(raw("search_products_notion.json"))])
    fetch.start_call()
    fetch.fetch_product_search("notion")
    assert not fetch.is_partial()


@pytest.mark.parametrize("error, raised", [
    ('{"message":"Internal server error","path":["product","detailedReviews"]}', fetch.ProductHuntUpstreamError),
    ('{"message":"Internal server error"}', fetch.ProductHuntUpstreamError),
    ('{"message":"This request could not be processed","path":["product"]}', fetch.ProductHuntBadRequest),
])
def test_a_null_record_beside_its_error_is_a_failure_not_an_unknown_record(site, error, raised):
    # The site failed to read the record: answering "not found" told the caller a product that exists does not.
    site([Response('{"data":{"product":null},"errors":[%s]}' % error)])
    with pytest.raises(raised) as failure:
        fetch.fetch_reviews("notion")
    assert not isinstance(failure.value, fetch.ProductHuntNotFound)


def test_a_null_record_is_not_found_when_the_error_is_another_fields(site):
    site([Response('{"data":{"product":null,"viewer":null},"errors":[{"message":"x","path":["viewer","abTest"]}]}')])
    with pytest.raises(fetch.ProductHuntNotFound):
        fetch.fetch_alternatives("zzz")
    site([Response(raw("product_not_found.json"))])            # and the last answer's errors are not kept
    with pytest.raises(fetch.ProductHuntNotFound):
        fetch.fetch_alternatives("zzz")


def test_the_product_survives_a_failed_about_tab(site):
    site([Response(raw("product_notion_layout.json")), Response('{"errors":[{"message":"Query has complexity of 9"}]}')])
    fetch.start_call()
    parts = fetch.fetch_product("notion")
    assert parts["layout"]["slug"] == "notion" and parts["about"] is None
    assert fetch.is_partial()


def test_categories_are_read_to_the_last_page(site):
    sessions = site([Response(raw("categories_list.json")), Response(raw("categories_list_page_2.json"))])
    assert len(fetch.fetch_categories()) == 22
    second = parse_qs(urlsplit(sessions[0].sent[1]["url"]).query)
    assert json.loads(second["variables"][0]) == {"cursor": "MjA"}


def test_what_each_list_call_sends(site):
    sessions = site([Response(raw("leaderboard_daily_page_2.json")), Response(raw("category_products_ai_agents.json")),
                     Response(raw("comments_saparo.json"))])
    fetch.fetch_leaderboard("daily", {"year": 2026, "month": 11, "day": 20}, page=2, featured=False, by_votes=True)
    fetch.fetch_category_products("ai-agents", page=3, sort="top_free", featured_only=False, tags=["open source"])
    fetch.fetch_comments("saparo-2", page=2, sort="DATE_DESC")
    sent = [json.loads(parse_qs(urlsplit(call["url"]).query)["variables"][0]) for call in sessions[0].sent]
    assert sent[0] == {"featured": False, "year": 2026, "month": 11, "day": 20, "order": "VOTES",
                       "cursor": "UG9zdDpNVGM6MA"}
    assert sent[1] == {"slug": "ai-agents", "order": "top_free", "page": 3, "pageSize": 15, "tags": ["open source"],
                       "featuredOnly": False}
    assert sent[2]["commentsListSubjectThreadsPage"] == 2 and sent[2]["commentsListSubjectThreadsLimit"] == 20
    assert sent[2]["order"] == "DATE_DESC" and sent[2]["slug"] == "saparo-2"
    assert sessions[0].sent[0]["headers"]["referer"] == "https://www.producthunt.com/leaderboard/daily/2026/11/20"


def test_a_category_is_featured_only_by_leaving_the_variable_out(site):
    # The site reads `featuredOnly: null` as false (3,800 products of ai-agents, not 904).
    sessions = site([Response(raw("category_products_ai_agents.json"))])
    fetch.fetch_category_products("ai-agents")
    sent = json.loads(parse_qs(urlsplit(sessions[0].sent[0]["url"]).query)["variables"][0])
    assert sent == {"slug": "ai-agents", "order": "highest_rated", "page": 1, "pageSize": 15, "tags": None}


# ---- the exits -----------------------------------------------------------------------

def challenge():
    return Response(raw("challenge_page.html"), status=403, headers={"cf-mitigated": "challenge"})


@hosted_only
def test_a_refused_address_moves_the_thread_to_the_fallback_exit(site, monkeypatch):
    monkeypatch.setattr(fetch.config, "PRODUCT_HUNT_EXIT", "datacenter")
    monkeypatch.setattr(fetch.config, "PRODUCT_HUNT_FALLBACK_EXIT", "us")
    sessions = site([challenge(), Response(raw("search_products_notion.json")),
                     Response(raw("search_products_notion.json"))])
    assert len(fetch.fetch_product_search("notion")["edges"]) == 10
    assert [session.exit for session in sessions] == ["datacenter", "us"]
    fetch.fetch_product_search("notion")                      # the hold runs: the same residential session
    assert len(sessions) == 2 and len(sessions[1].sent) == 2
    fetch._local.hold_until = 0                               # the hold is over: a fresh datacenter address
    site([Response(raw("search_products_notion.json"))])
    fetch.fetch_product_search("notion")
    assert sessions[-1].exit == "datacenter"


@hosted_only
def test_without_a_fallback_the_retry_takes_a_fresh_address_of_the_same_exit(site, monkeypatch):
    monkeypatch.setattr(fetch.config, "PRODUCT_HUNT_EXIT", "datacenter")
    monkeypatch.setattr(fetch.config, "PRODUCT_HUNT_FALLBACK_EXIT", None)
    sessions = site([challenge(), Response(raw("search_products_notion.json"))])
    fetch.fetch_product_search("notion")
    assert [session.exit for session in sessions] == ["datacenter", "datacenter"]


def test_a_block_that_never_lifts_is_blocked(site, monkeypatch):
    monkeypatch.setattr(fetch.config, "MAX_RETRIES", 3)
    sessions = site([challenge(), Response("Too many", status=429), challenge()])
    with pytest.raises(fetch.ProductHuntBlocked):
        fetch.fetch_product_search("notion")
    assert len(sessions) == 3


def test_a_transport_failure_is_retried_on_a_fresh_session_without_a_hold(site):
    sessions = site([ConnectionError("reset"), Response("<html>bad gateway</html>", status=502),
                     Response(raw("search_products_notion.json"))])
    assert len(fetch.fetch_product_search("notion")["edges"]) == 10
    assert len(sessions) == 3 and fetch._local.hold_until == 0
