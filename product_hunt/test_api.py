"""Offline tests for the /product-hunt/* endpoint functions: what each asks fetch for and what it answers.
fetch is replaced by the fixtures; the cache is bypassed."""
import json
import os
from datetime import date

import pytest

from marshmallow import ValidationError

from product_hunt import api, schemas

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
CACHED_CALL = api.cached_call          # the module's own, before no_cache replaces it


def data(name):
    with open(os.path.join(FIXTURES, name + ".json"), encoding="utf-8") as f:
        return json.load(f)["data"]


@pytest.fixture(autouse=True)
def no_cache(monkeypatch):
    monkeypatch.setattr(api, "cached_call", lambda namespace, key, fn, ttl: fn(**key))


class Store:
    """A response cache in memory: what cache.cached_call reads and writes."""

    def __init__(self):
        self.rows = {}

    def get(self, namespace, key):
        row = (namespace, json.dumps(key, sort_keys=True))
        return {"data": self.rows[row]} if row in self.rows else None

    def put(self, namespace, key, result, ttl):
        self.rows[(namespace, json.dumps(key, sort_keys=True))] = result


@pytest.fixture
def store(monkeypatch):
    """The endpoints on the module's own cached_call, over a cache in memory. Only the hosted
    cache.py has the storage() these tests swap; the open-source kit ships a stand-in without one,
    so the tests that need it skip there."""
    if not hasattr(api.cache, "storage"):
        pytest.skip("needs the hosted response cache (cache.storage); this cache.py is the kit's stand-in")
    store = Store()
    monkeypatch.setattr(api, "cached_call", CACHED_CALL)
    monkeypatch.setattr(api.cache, "storage", lambda: store)
    api.fetch.start_call()
    yield store
    api.fetch.start_call()


@pytest.fixture
def leaderboard(monkeypatch):
    asked = []

    def fetch_leaderboard(period, when, page=1, featured=True, by_votes=False):
        asked.append({"period": period, "when": when, "page": page, "featured": featured, "by_votes": by_votes})
        return data("leaderboard_daily")["homefeedItems"]
    monkeypatch.setattr(api.fetch, "fetch_leaderboard", fetch_leaderboard)
    monkeypatch.setattr(api, "_today", lambda: date(2026, 11, 20))
    return asked


def test_daily_leaderboard_of_a_date(leaderboard):
    result = api.leaderboard_daily(date="2026-11-19", featured_only=False, sort="votes", page=2)
    assert leaderboard == [{"period": "daily", "when": {"year": 2026, "month": 11, "day": 19}, "page": 2,
                            "featured": False, "by_votes": True}]
    assert result["period"] == {"type": "daily", "date": "2026-11-19", "year": 2026, "month": 11, "day": 19}
    assert result["is_featured_only"] is False and result["sort"] == "votes" and len(result["launches"]) == 17
    assert result["pagination"] == {"page": 2, "items_per_page": 17, "total_pages": None, "total_count": None,
                                    "has_next": True}


def test_leaderboards_default_to_the_sites_own_today(leaderboard):
    api.leaderboard_daily(date=None, featured_only=True, sort="rank", page=1)
    api.leaderboard_weekly(year=None, week=None, featured_only=True, sort="rank", page=1)
    api.leaderboard_monthly(year=None, month=None, featured_only=True, sort="rank", page=1)
    api.leaderboard_yearly(year=None, featured_only=True, sort="rank", page=1)
    api.leaderboard_weekly(year=2025, week=3, featured_only=True, sort="rank", page=1)
    assert [call["when"] for call in leaderboard] == [
        {"year": 2026, "month": 11, "day": 20}, {"year": 2026, "week": 47}, {"year": 2026, "month": 11},
        {"year": 2026}, {"year": 2025, "week": 3}]
    assert [call["period"] for call in leaderboard][:4] == ["daily", "weekly", "monthly", "yearly"]


def test_user_details_keeps_the_data_only_values_behind_the_switch(monkeypatch):
    parts = {"layout": data("user_rrhoover_layout")["profile"], "about": data("user_rrhoover_about")["profile"]}
    monkeypatch.setattr(api.fetch, "fetch_user", lambda username: parts)
    monkeypatch.setattr(api.config, "PRODUCT_HUNT_SHOW_PROFILE_DATA_ONLY", False, raising=False)
    user = api.user_details(username="rrhoover")
    assert user["joined_at"] is None and user["streak_days"] is None
    assert user["twitter_username"] == "rrhoover" and user["kitty_coins"]["all_time"]["value"] == 56573.82
    monkeypatch.setattr(api.config, "PRODUCT_HUNT_SHOW_PROFILE_DATA_ONLY", True, raising=False)
    user = api.user_details(username="rrhoover")
    assert user["joined_at"] == "2013-11-22T07:28:43Z" and user["streak_days"] == 1


def test_the_switch_is_part_of_the_cache_key(monkeypatch, store):
    # A row written while the switch was on must not be served once it is off (the row lives an hour).
    parts = {"layout": data("user_rrhoover_layout")["profile"], "about": data("user_rrhoover_about")["profile"]}
    monkeypatch.setattr(api.fetch, "fetch_user", lambda username: parts)
    monkeypatch.setattr(api.config, "PRODUCT_HUNT_SHOW_PROFILE_DATA_ONLY", True, raising=False)
    assert api.user_details(username="rrhoover")["joined_at"] == "2013-11-22T07:28:43Z"
    monkeypatch.setattr(api.config, "PRODUCT_HUNT_SHOW_PROFILE_DATA_ONLY", False, raising=False)
    user = api.user_details(username="rrhoover")
    assert user["joined_at"] is None and user["streak_days"] is None and len(store.rows) == 2


def test_a_record_missing_its_second_call_is_not_stored(monkeypatch, store):
    # The about tab failed: media and recent_launches are null. Stored, that answer was served for an hour.
    answers = {"ProductsPageLayout": data("product_notion_layout"), "ProductAboutPage": None}

    def graphql(name, changed, label, referer=None):
        if answers[name] is None:
            raise api.fetch.ProductHuntUpstreamError("HTTP 502")
        return answers[name]
    monkeypatch.setattr(api.fetch, "graphql", graphql)
    product = api.product_details(product="notion")
    assert product["name"] == "Notion" and product["media"] is None and store.rows == {}
    answers["ProductAboutPage"] = data("product_notion_about")
    assert len(api.product_details(product="notion")["media"]) == 3 and len(store.rows) == 1
    answers["ProductsPageLayout"] = None                       # served from the row now
    assert len(api.product_details(product="notion")["media"]) == 3


def test_a_profile_missing_its_second_call_is_not_stored(monkeypatch, store):
    def graphql(name, changed, label, referer=None):
        if name == "ProfileAboutPage":
            raise api.fetch.ProductHuntUpstreamError("HTTP 502")
        return data("user_rrhoover_layout")
    monkeypatch.setattr(api.fetch, "graphql", graphql)
    user = api.user_details(username="rrhoover")
    assert user["username"] == "rrhoover" and user["links"] is None and store.rows == {}


def test_category_products_lowercases_the_tags_and_names_the_filters(monkeypatch):
    asked = []

    def fetch_category_products(category, page, sort, featured_only, tags):
        asked.append((category, page, sort, featured_only, tags))
        return data("category_products_ai_agents")["productCategory"]
    monkeypatch.setattr(api.fetch, "fetch_category_products", fetch_category_products)
    result = api.category_products(category="ai-agents", page=1, sort="top_free", featured_only=True,
                                   tags=["Open Source", "github"])
    assert asked == [("ai-agents", 1, "top_free", True, ["github", "open source"])]
    assert result["tags"] == ["github", "open source"] and result["sort"] == "top_free"
    assert result["category"]["slug"] == "ai-agents" and len(result["products"]) == 15


def test_topic_products_answers_the_callers_sort_name(monkeypatch):
    monkeypatch.setattr(api.fetch, "fetch_topic_products",
                        lambda topic, page, sort, featured_only: data("topic_products_ai")["topic"])
    result = api.topic_products(topic="artificial-intelligence", page=1, sort="posts_count", featured_only=False)
    assert result["sort"] == "most_launches" and result["is_featured_only"] is False


def test_search_answers_carry_the_query(monkeypatch):
    monkeypatch.setattr(api.fetch, "fetch_product_search", lambda query, page: data("search_products_notion")["productSearch"])
    monkeypatch.setattr(api.fetch, "fetch_launch_search",
                        lambda query, page, featured, topics: data("search_launches_notion")["postSearch"])
    assert api.products_search(query="notion", page=1)["query"] == "notion"
    result = api.launches_search(query="notion", page=1, featured_only=True, topic="Productivity")
    assert result["topic"] == "Productivity" and result["is_featured_only"] is True and len(result["launches"]) == 10


# ---- the page caps -------------------------------------------------------------------

LIST_ENDPOINTS = sorted(name for name, value in vars(api).items() if hasattr(value, "page_schema"))
REQUIRED = {"product": "notion", "launch": "notion-2-0", "comment": "588035", "query": "notion",
            "category": "productivity", "topic": "productivity", "username": "rrhoover"}


def offers_next(answer):
    """route_glue.paginate's rule: `has_next` when the answer sets it, else page < total_pages."""
    paging = answer["pagination"]
    return paging["has_next"] if "has_next" in paging else paging["page"] < paging["total_pages"]


def list_input(schema, page):
    fields = schema().fields
    return schema().load({**{key: value for key, value in REQUIRED.items() if key in fields and fields[key].required},
                          "page": page})


def test_every_list_schema_has_its_list_endpoint():
    with_page = {value for name, value in vars(schemas).items()
                 if name.endswith("Schema") and not name.endswith("BaseSchema") and "page" in value().fields}
    assert {getattr(api, name).page_schema for name in LIST_ENDPOINTS} == with_page and len(with_page) == 19


@pytest.mark.parametrize("name", LIST_ENDPOINTS)
@pytest.mark.parametrize("paging", [{"total_pages": 99999, "total_count": 999999},                # a stated total
                                    {"total_pages": None, "total_count": None, "has_next": True},  # "there is more"
                                    {"total_pages": 99999, "total_count": None, "has_next": True}])  # a search
def test_no_list_offers_a_next_link_past_its_cap(monkeypatch, name, paging):
    endpoint = getattr(api, name)
    schema = endpoint.page_schema
    cap = schemas.max_page_of(schema)

    def answer(page):
        row = {"period": {}, "rows": [], "pagination": {"page": page, "items_per_page": 10, **paging}}
        monkeypatch.setattr(api, "cached_call", lambda namespace, key, fn, ttl: row)
        return endpoint(**list_input(schema, page)), row

    at_cap, row = answer(cap)
    assert not offers_next(at_cap)
    assert row["pagination"] == {"page": cap, "items_per_page": 10, **paging}      # the cached row is left as it was
    assert at_cap["pagination"]["total_count"] == paging["total_count"]            # the site's total stays
    assert offers_next(answer(cap - 1)[0])
    with pytest.raises(ValidationError):
        list_input(schema, cap + 1)


def test_a_list_that_ends_before_its_cap_is_left_as_it_is(monkeypatch):
    row = {"products": [], "pagination": {"page": 3, "items_per_page": 15, "total_pages": 13205, "total_count": 198061}}
    monkeypatch.setattr(api, "cached_call", lambda namespace, key, fn, ttl: row)
    assert api.topic_products(**list_input(schemas.TopicProductsSchema, 3)) is row
