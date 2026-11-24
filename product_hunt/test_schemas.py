"""Offline tests for the /product-hunt/* request schemas: accepted forms, rejected forms, the error message."""
import pytest

from product_hunt import schemas
from schema_fields import load_query


def ok(schema, query):
    data, error = load_query(schema, query)
    assert error is None, error
    return data


def bad(schema, query, field):
    data, error = load_query(schema, query)
    assert data is None and field in error["errors"], error
    return error["errors"][field][0]


def test_product_accepts_a_slug_an_id_or_a_link():
    assert ok(schemas.ProductSchema, {"product": "notion"}) == {"product": "notion"}
    assert ok(schemas.ProductSchema, {"product": "106091"}) == {"product": "106091"}
    assert ok(schemas.ProductSchema, {"product": "https://www.producthunt.com/products/notion/reviews"}) == {"product": "notion"}


def test_product_rejections():
    assert "producthunt.com" in bad(schemas.ProductSchema, {"product": "https://example.com/products/notion"}, "product")
    assert "not a product page" in bad(schemas.ProductSchema, {"product": "https://www.producthunt.com/@rrhoover"}, "product")
    bad(schemas.ProductSchema, {}, "product")
    bad(schemas.ProductSchema, {"product": ""}, "product")
    bad(schemas.ProductSchema, {"product": "notion", "extra": "1"}, "extra")


def test_search_schemas():
    assert ok(schemas.ProductSearchSchema, {"query": " notion  ai "}) == {"query": "notion ai", "page": 1}
    assert ok(schemas.UserSearchSchema, {"query": "ryan", "page": "3"})["page"] == 3
    bad(schemas.ProductSearchSchema, {}, "query")
    bad(schemas.ProductSearchSchema, {"query": "notion", "page": "1001"}, "page")
    bad(schemas.ProductSearchSchema, {"query": "notion", "page": "0"}, "page")
    launches = ok(schemas.LaunchSearchSchema, {"query": "notion"})
    assert launches == {"query": "notion", "page": 1, "featured_only": True, "topic": None}
    assert ok(schemas.LaunchSearchSchema, {"query": "notion", "featured_only": "false", "topic": "Productivity"}) == {
        "query": "notion", "page": 1, "featured_only": False, "topic": "Productivity"}
    bad(schemas.LaunchSearchSchema, {"query": "notion", "featured_only": "maybe"}, "featured_only")


def test_reviews_schema():
    assert ok(schemas.ProductReviewsSchema, {"product": "notion"}) == {
        "product": "notion", "page": 1, "sort": "informative", "type": "all", "rating": None, "query": None}
    data = ok(schemas.ProductReviewsSchema, {"product": "notion", "sort": "Lowest_Rated", "type": "founder",
                                             "rating": "2", "query": "offline", "page": "4"})
    assert data == {"product": "notion", "page": 4, "sort": "lowest_rated", "type": "founder", "rating": 2,
                    "query": "offline"}
    assert ok(schemas.ProductReviewsSchema, {"product": "notion", "sort": ""})["sort"] == "informative"
    assert "Must be one of" in bad(schemas.ProductReviewsSchema, {"product": "notion", "sort": "best"}, "sort")
    bad(schemas.ProductReviewsSchema, {"product": "notion", "type": "verified"}, "type")
    bad(schemas.ProductReviewsSchema, {"product": "notion", "rating": "6"}, "rating")
    bad(schemas.ProductReviewsSchema, {"product": "notion", "rating": "0"}, "rating")


def test_product_list_schemas_map_the_sort_to_the_site_token():
    assert ok(schemas.ProductLaunchesSchema, {"product": "notion"})["sort"] == "DATE"
    assert ok(schemas.ProductLaunchesSchema, {"product": "notion", "sort": "votes"})["sort"] == "VOTES"
    assert ok(schemas.ProductAlternativesSchema, {"product": "notion", "sort": "highest_rated"})["sort"] == "highest_rated"
    bad(schemas.ProductAlternativesSchema, {"product": "notion", "sort": "cheapest"}, "sort")
    for schema in (schemas.ProductMakersSchema, schemas.ProductAwardsSchema, schemas.ProductCustomersSchema):
        assert ok(schema, {"product": "notion", "page": "2"}) == {"product": "notion", "page": 2}
        bad(schema, {"product": "notion", "sort": "newest"}, "sort")          # a param the endpoint has not got


def test_launch_and_comment_schemas():
    link = "https://www.producthunt.com/products/notion/launches/notion-custom-agents"
    assert ok(schemas.LaunchSchema, {"launch": link}) == {"launch": "notion-custom-agents"}
    assert ok(schemas.LaunchSchema, {"launch": "1085132"}) == {"launch": "1085132"}
    assert "not a launch page" in bad(schemas.LaunchSchema, {"launch": "https://www.producthunt.com/products/notion"}, "launch")
    assert ok(schemas.LaunchCommentsSchema, {"launch": "saparo-2"}) == {"launch": "saparo-2", "page": 1, "sort": "VOTES"}
    assert ok(schemas.LaunchCommentsSchema, {"launch": "saparo-2", "sort": "newest"})["sort"] == "DATE_DESC"
    assert ok(schemas.LaunchCommentsSchema, {"launch": "saparo-2", "sort": "oldest"})["sort"] == "DATE"
    bad(schemas.LaunchCommentsSchema, {"launch": "saparo-2", "sort": "top"}, "sort")
    assert ok(schemas.CommentRepliesSchema, {"comment": "4824410"}) == {"comment": "4824410", "page": 1}
    assert ok(schemas.CommentRepliesSchema, {"comment": "https://www.producthunt.com/products/trace?comment=4824410"})["comment"] == "4824410"
    bad(schemas.CommentRepliesSchema, {"comment": "first"}, "comment")


def test_leaderboard_schemas():
    assert ok(schemas.DailyLeaderboardSchema, {}) == {"featured_only": True, "sort": "rank", "page": 1, "date": None}
    data = ok(schemas.DailyLeaderboardSchema, {"date": "2026-11-20", "featured_only": "false", "sort": "votes", "page": "2"})
    assert data == {"featured_only": False, "sort": "votes", "page": 2, "date": "2026-11-20"}
    assert "first leaderboard" in bad(schemas.DailyLeaderboardSchema, {"date": "2013-11-20"}, "date")
    assert "YYYY-MM-DD" in bad(schemas.DailyLeaderboardSchema, {"date": "20-11-2026"}, "date")
    bad(schemas.DailyLeaderboardSchema, {"date": "2099-01-01"}, "date")
    bad(schemas.DailyLeaderboardSchema, {"sort": "newest"}, "sort")
    assert ok(schemas.WeeklyLeaderboardSchema, {"year": "2026", "week": "47"})["week"] == 47
    bad(schemas.WeeklyLeaderboardSchema, {"year": "2026", "week": "0"}, "week")
    bad(schemas.WeeklyLeaderboardSchema, {"year": "2026", "week": "54"}, "week")
    bad(schemas.MonthlyLeaderboardSchema, {"year": "2026", "month": "13"}, "month")
    bad(schemas.YearlyLeaderboardSchema, {"year": "2012"}, "year")
    assert ok(schemas.YearlyLeaderboardSchema, {}) == {"featured_only": True, "sort": "rank", "page": 1, "year": None}


def test_category_and_topic_schemas():
    assert ok(schemas.CategoriesListSchema, {}) == {}
    assert ok(schemas.CategoryProductsSchema, {"category": "https://www.producthunt.com/categories/ai-agents"}) == {
        "category": "ai-agents", "page": 1, "sort": "highest_rated", "featured_only": True, "tags": None}
    data = ok(schemas.CategoryProductsSchema, {"category": "ai-agents", "sort": "top_free", "tags": "open source, github"})
    assert data["sort"] == "top_free" and data["tags"] == ["open source", "github"]
    bad(schemas.CategoryProductsSchema, {"category": "ai-agents", "sort": "experiment"}, "sort")
    assert ok(schemas.TopicsListSchema, {}) == {"query": None, "page": 1}
    assert ok(schemas.TopicProductsSchema, {"topic": "artificial-intelligence", "sort": "most_launches"})["sort"] == "posts_count"
    assert ok(schemas.TopicProductsSchema, {"topic": "artificial-intelligence", "sort": "recent_launches"})["sort"] == "most_recent_launch"
    bad(schemas.TopicProductsSchema, {"topic": "artificial-intelligence", "sort": "trending"}, "sort")
    bad(schemas.TopicProductsSchema, {"topic": "https://www.producthunt.com/categories/ai-agents"}, "topic")


@pytest.mark.parametrize("schema, required, cap", [
    (schemas.TopicProductsSchema, {"topic": "productivity"}, 20000),
    (schemas.CategoryProductsSchema, {"category": "productivity"}, 5000),
    (schemas.DailyLeaderboardSchema, {}, 20000),
    (schemas.WeeklyLeaderboardSchema, {}, 20000),
    (schemas.MonthlyLeaderboardSchema, {}, 20000),
    (schemas.YearlyLeaderboardSchema, {}, 20000),
])
def test_the_long_lists_page_to_their_cap(schema, required, cap):
    """The Productivity topic has 13,205 pages and its category 2,493 (2026-11-23): the old caps of
    10,000 and 2,000 answered a 400 on the `next` link of the last page they took."""
    assert schemas.max_page_of(schema) == cap
    assert ok(schema, {**required, "page": str(cap)})["page"] == cap
    bad(schema, {**required, "page": str(cap + 1)}, "page")


def test_user_schemas():
    assert ok(schemas.UserSchema, {"username": "@rrhoover"}) == {"username": "rrhoover"}
    assert ok(schemas.UserSchema, {"username": "https://www.producthunt.com/@rrhoover"}) == {"username": "rrhoover"}
    assert ok(schemas.UserLaunchesSchema, {"username": "rrhoover", "page": "2"}) == {"username": "rrhoover", "page": 2}
    assert "username" in bad(schemas.UserSchema, {"username": "ryan hoover"}, "username")


ROUTE_SCHEMAS = [name for name in dir(schemas) if name.endswith("Schema") and not name.endswith("BaseSchema")]


@pytest.mark.parametrize("name", ROUTE_SCHEMAS)
def test_an_optional_param_sent_empty_is_the_absent_param(name):
    """A form or an automation that sends every field (`page=&featured_only=&date=`): `page=` and
    `date=` were a 400, and `featured_only=` was read as false."""
    cls = getattr(schemas, name)
    required = {key: "4824410" if key == "comment" else "notion" for key, field in cls().fields.items() if field.required}
    absent = ok(cls, required)
    for key, field in cls().fields.items():
        if not field.required:
            for empty in ("", "   "):
                assert ok(cls, {**required, key: empty}) == absent, key
    assert ok(cls, {**required, **{key: "" for key, field in cls().fields.items() if not field.required}}) == absent
    for key in required:
        bad(cls, {**required, key: ""}, key)


def test_an_empty_flag_keeps_its_default_and_a_given_one_is_read():
    assert ok(schemas.DailyLeaderboardSchema, {"featured_only": "", "page": "", "date": ""}) == {
        "featured_only": True, "sort": "rank", "page": 1, "date": None}
    assert ok(schemas.DailyLeaderboardSchema, {"featured_only": "false"})["featured_only"] is False
    bad(schemas.DailyLeaderboardSchema, {"page": "x"}, "page")


@pytest.mark.parametrize("name", [name for name in dir(schemas) if name.endswith("Schema") and name != "BaseSchema"])
def test_every_field_has_a_description(name):
    for field_name, field in getattr(schemas, name)().fields.items():
        assert field.metadata.get("description"), f"{name}.{field_name}"
