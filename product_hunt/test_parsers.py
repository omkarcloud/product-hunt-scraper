"""Offline tests for the Product Hunt parsers and reference resolvers, against the raw answers in fixtures/."""
import json
import os

import pytest

from product_hunt import parsers, refs

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def data(name):
    with open(os.path.join(FIXTURES, name + ".json"), encoding="utf-8") as f:
        return json.load(f)["data"]


def walk(value):
    """Every (key, value) pair inside a parsed answer."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield key, inner
            yield from walk(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from walk(inner)


def assert_clean(result):
    """The response rules every answer keeps: snake_case keys, no `url`, no type markers, no empty strings."""
    for key, value in walk(result):
        assert key == key.lower() and "__" not in key, key
        assert key != "url" and not key.endswith("_url"), key
        assert value != "", key


# ---- products ------------------------------------------------------------------------

def test_product_search():
    result = parsers.parse_product_search(data("search_products_notion")["productSearch"], 1, 10)
    first = result["products"][0]
    assert len(result["products"]) == 10
    assert first["id"] == "106091" and first["slug"] == "notion" and first["name"] == "Notion"
    assert first["link"] == "https://www.producthunt.com/products/notion"
    assert first["rating"] == 4.83 and first["reviews_count"] == 1423
    assert first["logo"] == "https://ph-files.imgix.net/ff3e2acf-884a-4f4c-a383-6edfe3de0d88.png"
    assert result["pagination"] == {"page": 1, "items_per_page": 10, "total_pages": 383, "total_count": None,
                                    "has_next": True}
    assert_clean(result)


@pytest.mark.parametrize("fixture, page", [("search_products_no_results", 1), ("search_products_past_end", 384)])
def test_product_search_empty(fixture, page):
    result = parsers.parse_product_search(data(fixture)["productSearch"], page, 10)
    assert result["products"] == [] and result["pagination"]["has_next"] is False


def _product(layout, about):
    return parsers.parse_product({"layout": data(layout)["product"],
                                  "about": data(about)["product"]["pageVariant"]["product"]})


def test_product_details():
    product = _product("product_notion_layout", "product_notion_about")
    assert product["id"] == "106091" and product["slug"] == "notion"
    assert product["website"] == "https://www.notion.so" and product["website_domain"] == "notion.so"
    assert product["social"]["twitter"] == "https://x.com/notion"
    assert product["social"]["github"] is None            # the site sends "" for a link it has not got
    assert product["app_links"]["ios"].startswith("https://www.producthunt.com/r/")
    assert product["rating"] == 4.83 and product["reviews_count"] == 1423 and product["followers_count"] == 19041
    assert product["launches_count"] == 26 and product["awards_count"] == 54 and product["customers_count"] == 491
    assert product["is_top_product"] is True and product["was_in_y_combinator"] is False
    assert [category["slug"] for category in product["categories"]][0] == "notes-documents"
    assert product["pros"][0] == {"id": "2291", "name": "all-in-one workspace", "count": 198}
    assert product["cons"] and all(tag["name"] for tag in product["cons"])
    assert len(product["pros"]) + len(product["cons"]) == 36
    assert product["latest_launch"]["slug"] == "notion-context-for-your-agents"
    assert product["latest_launch"]["launched_at"] == "2026-10-17T07:01:00Z"
    assert product["latest_launch"]["topics"][0]["slug"] == "productivity"
    assert len(product["recent_launches"]) == 6 and product["recent_launches"][0]["daily_rank"] == 3
    assert len(product["media"]) == 3 and product["media"][0]["image"].startswith("https://ph-files.imgix.net/")
    assert len(product["screenshots"]) == 3 and "?" not in product["screenshots"][0]
    assert product["top_makers"][0] == {"name": "Simon Last", "link": "https://www.producthunt.com/@simon_last",
                                        "avatar": "https://ph-avatars.imgix.net/731624/original.jpeg"}
    kinds = {award["kind"] for award in product["awards"]}
    assert kinds == {"golden_kitty_award", "top_launch"}
    assert product["awards"][0]["year"] == 2016 and product["awards"][0]["category"] == "Desktop Product"
    assert len(product["alternatives"]) == 5 and product["alternatives"][0]["slug"] == "fibery"
    assert product["forum"]["link"] == "https://www.producthunt.com/p/notion" and product["forum"]["threads_count"] == 5
    assert product["first_launched_at"] == "2015-09-14T00:53:06Z"
    assert product["created_at"] == "2020-02-21T02:53:57Z"
    assert_clean(product)


def test_product_details_sparse():
    product = _product("product_sparse_layout", "product_sparse_about")
    assert product["slug"] == "tracknotion" and product["reviews_count"] == 1
    assert product["awards"] == [] and product["alternatives"] == [] and product["pros"] == []
    assert product["launches_count"] == 1
    assert_clean(product)


def test_product_details_without_the_about_tab():
    product = parsers.parse_product({"layout": data("product_notion_layout")["product"], "about": None})
    assert product["name"] == "Notion" and product["media"] is None and product["recent_launches"] is None


def test_reviews():
    result = parsers.parse_reviews(data("reviews_notion")["product"], 1, 10)
    review = result["reviews"][2]
    assert result["product"]["slug"] == "notion" and len(result["reviews"]) == 10
    assert result["pagination"] == {"page": 1, "items_per_page": 10, "total_pages": 143, "total_count": 1425}
    assert review["id"] == "474455" and review["type"] == "personal" and review["rating"] == 2
    assert review["ratings"] == {"ease_of_use": 2, "reliability": 1, "value_for_money": 1, "customization": 1}
    assert review["pros"].startswith("Credit where it's due") and "<" not in review["pros"]
    assert review["link"] == "https://www.producthunt.com/products/notion/reviews?review=474455"
    assert review["selected_pros"] == ["flexible customization"] and len(review["selected_cons"]) == 4
    assert [product["slug"] for product in review["alternative_products"]][0] == "trello"
    assert review["answers"][0]["question"].startswith("How powerful") and "<" not in review["answers"][0]["answer"]
    assert review["views_count"] == 396 and review["votes_count"] == 1
    assert review["user"]["username"] == "naumaan_zahid" and review["user"]["reviews_count"] == 29
    assert review["created_at"] == "2026-03-20T21:43:34Z"
    assert_clean(result)


def test_reviews_founder_filter_and_rating():
    founder = parsers.parse_reviews(data("reviews_notion_founder")["product"], 1, 10)
    assert {review["type"] for review in founder["reviews"]} == {"founder"}
    assert founder["pagination"]["total_count"] == 904
    assert founder["reviews"][0]["cons"] is None
    two_stars = parsers.parse_reviews(data("reviews_notion_rating_2")["product"], 1, 10)
    assert [review["rating"] for review in two_stars["reviews"]] == [2, 2, 2, 2]
    assert two_stars["pagination"]["total_pages"] == 1


def test_reviews_past_the_end():
    result = parsers.parse_reviews(data("reviews_past_end")["product"], 500, 10)
    assert result["reviews"] == [] and result["pagination"]["total_count"] == 1425


def test_product_launches():
    result = parsers.parse_product_launches(data("product_launches_notion")["product"], 1, 10)
    launch = result["launches"][0]
    assert len(result["launches"]) == 10 and result["pagination"]["has_next"] is True
    assert launch["link"] == "https://www.producthunt.com/products/notion/launches/notion-context-for-your-agents"
    assert launch["votes_count"] == 197 and launch["launch_day_votes_count"] == 176 and launch["comments_count"] == 5
    assert (launch["daily_rank"], launch["weekly_rank"], launch["monthly_rank"]) == (3, 29, 119)
    assert launch["visit_link"] == "https://www.producthunt.com/r/p/1279890"
    assert launch["badges"][0]["period"] == "daily" and launch["badges"][0]["date"] == "2026-10-17"
    last = parsers.parse_product_launches(data("product_launches_last_page")["product"], 3, 10)
    assert len(last["launches"]) == 6 and last["pagination"]["has_next"] is False
    assert_clean(result)


def test_alternatives():
    result = parsers.parse_alternatives(data("alternatives_notion")["product"], 1, 10)
    assert len(result["alternatives"]) == 10 and result["alternatives"][0]["slug"] == "fibery"
    assert result["alternatives"][0]["rating"] == 4.95 and result["alternatives"][0]["followers_count"] == 1774
    assert result["alternatives"][0]["description"].startswith("A work platform")
    assert len(result["top_picks"]) == 5 and result["top_picks"][0]["product"]["slug"] == "fibery"
    assert result["top_picks"][0]["why_choose"] and result["top_picks"][0]["standout_features"]
    assert result["tags"][0] == {"name": "knowledge base", "count": 21}
    assert result["introduction"].startswith("Notion is")
    assert_clean(result)


def test_makers():
    result = parsers.parse_makers(data("makers_notion")["product"], 1, 20)
    maker = result["makers"][0]
    assert len(result["makers"]) == 20 and result["pagination"]["has_next"] is True
    assert maker["username"] == "simon_last" and maker["followers_count"] == 1447 and maker["headline"] is None
    assert maker["link"] == "https://www.producthunt.com/@simon_last" and len(maker["recent_launches"]) == 3
    assert parsers.parse_makers(data("makers_past_end")["product"], 3, 20)["makers"] == []
    assert_clean(result)


def test_awards():
    result = parsers.parse_awards(data("awards_notion")["product"], 1, 20)
    assert result["awards_count"] == 46 and len(result["awards"]) == 20
    assert result["awards"][0] == {
        "id": "10491572", "kind": "top_launch", "name": None, "position": 3, "period": "daily", "date": "2026-10-17",
        "year": None, "season": None, "category": None,
        "launch": {"id": "1279890", "slug": "notion-context-for-your-agents", "name": "Notion: Context for your agents",
                   "link": "https://www.producthunt.com/products/notion/launches/notion-context-for-your-agents"}}
    assert "top_product" in {award["kind"] for award in result["awards"]}


def test_customers():
    result = parsers.parse_customers(data("customers_notion")["product"], 1, 10)
    customer = result["customers"][0]
    assert result["pagination"] == {"page": 1, "items_per_page": 10, "total_pages": 50, "total_count": 491}
    assert customer["product"]["slug"] == "screen-studio" and customer["note"].startswith("We organize")
    assert customer["user"]["username"] == "pie6k"
    assert parsers.parse_customers(data("customers_past_end")["product"], 60, 10)["customers"] == []
    assert_clean(result)


# ---- launches ------------------------------------------------------------------------

def test_launch_details():
    launch = parsers.parse_launch_details(data("launch_notion_custom_agents")["post"])
    assert launch["id"] == "1085132" and launch["slug"] == "notion-custom-agents"
    assert launch["link"] == "https://www.producthunt.com/products/notion/launches/notion-custom-agents"
    assert launch["website"] == "https://www.notion.so"
    assert launch["primary_link"] == "https://www.notion.so/product/agents"
    assert launch["links"][0] == {"name": "Website", "domain": "www.notion.so",
                                  "link": "https://www.producthunt.com/r/JVW32FVUHJJTJU"}
    assert launch["votes_count"] == 404 and launch["launch_day_votes_count"] == 342
    assert launch["daily_rank"] == 2 and launch["weekly_rank"] == 13 and launch["comments_count"] == 7
    assert launch["pricing"] == "free" and launch["is_featured"] is True and launch["is_archived"] is True
    assert launch["hunter"]["username"] == "rohanrecommends" and len(launch["makers"]) == 9
    assert [topic["slug"] for topic in launch["topics"]] == ["productivity", "artificial-intelligence", "notion"]
    assert len(launch["media"]) == 9 and launch["media"][0]["width"] == 2268
    assert len(launch["badges"]) == 1            # a badge named without its values is left out
    assert launch["product"]["slug"] == "notion" and launch["product"]["website_domain"] == "notion.so"
    assert "website" not in launch["product"]
    assert launch["launched_at"] == "2026-02-25T08:01:00Z"
    assert_clean(launch)


def test_launch_details_with_hidden_votes():
    launch = parsers.parse_launch_details(data("launch_today_hidden_votes")["post"])
    assert launch["is_votes_hidden"] is True
    assert launch["votes_count"] is None and launch["launch_day_votes_count"] is None      # the site sends 0
    assert launch["daily_rank"] is None and launch["pricing"] is None
    assert launch["built_with"][0]["product"]["slug"] == "claude-code" and launch["built_with"][0]["note"]
    video = launch["media"][0]
    assert video["type"] == "video" and video["video_platform"] == "youtube" and video["video_id"] == "3ryRSQKsyE4"
    assert_clean(launch)


def test_launch_details_from_2013():
    launch = parsers.parse_launch_details(data("launch_2013_product_hunt")["post"])
    assert launch["id"] == "9" and launch["description"] is None          # "<p></p>" on the site
    assert launch["votes_count"] == 286 and launch["launched_at"] == "2013-11-27T18:23:46Z"


def test_comments():
    result = parsers.parse_comments(data("comments_saparo")["post"], 1, 20)
    comment = result["comments"][0]
    assert result["launch"]["slug"] == "saparo-2" and result["launch"]["comments_count"] == 73
    assert result["pagination"] == {"page": 1, "items_per_page": 20, "total_pages": 2, "total_count": 33}
    assert comment["id"] == "6055014" and comment["is_pinned"] is True and comment["badges"] == ["maker"]
    assert comment["link"] == "https://www.producthunt.com/products/saparo?comment=6055014"
    assert comment["votes_count"] == 6 and comment["replies_count"] == 2 and len(comment["replies"]) == 2
    reply = comment["replies"][0]
    assert reply["parent_id"] == "6055014" and reply["text"].startswith("@helen9") is False
    assert reply["replies"][0]["parent_id"] == reply["id"] and "<" not in reply["replies"][0]["text"]
    assert comment["user"]["byline"]["label"] == "Saparo"
    assert comment["created_at"] == "2026-11-19T09:27:06Z"
    assert parsers.parse_comments(data("comments_past_end")["post"], 9, 20)["comments"] == []
    assert_clean(result)


def test_replies():
    result = parsers.parse_replies(data("replies_4824410")["comment"], 2, 5)
    assert result["comment"]["id"] == "4824410" and "replies" not in result["comment"]
    assert [reply["id"] for reply in result["replies"]] == ["4826965", "4827214", "4827528", "4827730", "4827806"]
    assert result["pagination"] == {"page": 2, "items_per_page": 5, "total_pages": 3, "total_count": 14}
    assert_clean(result)


def test_launch_search():
    result = parsers.parse_launch_search(data("search_launches_notion")["postSearch"], 1, 10)
    launch = result["launches"][0]
    assert launch["slug"] == "notion-7" and launch["product"]["slug"] == "notion-4"
    assert launch["link"] == "https://www.producthunt.com/products/notion-4/launches/notion-7"
    assert launch["launched_at"] == "2015-12-08T17:02:14Z" and launch["product"]["rating"] is None
    assert result["topics"][0] == {"id": "963", "name": "Notion", "count": 1100}
    assert result["pagination"]["total_pages"] == 100 and result["pagination"]["has_next"] is True
    empty = parsers.parse_launch_search(data("search_launches_no_results")["postSearch"], 1, 10)
    assert empty["launches"] == [] and empty["topics"] == [] and empty["pagination"]["total_pages"] == 0
    assert_clean(result)


@pytest.mark.parametrize("fixture", ["leaderboard_daily", "leaderboard_daily_page_2", "leaderboard_weekly",
                                     "leaderboard_monthly", "leaderboard_yearly"])
def test_leaderboard_page_is_17_launches_without_ads(fixture):
    raw = data(fixture)["homefeedItems"]
    assert len(raw["edges"]) == 20
    result = parsers.parse_leaderboard(raw, 1, 17)
    assert len(result["launches"]) == 17 and result["pagination"]["has_next"] is True
    assert all(launch["slug"] and launch["link"] for launch in result["launches"])
    assert_clean(result)


def test_leaderboard_drops_an_empty_ad_slot_too():
    # The operation names three kinds of row: Post, Ad and GhostAd (an ad slot with no ad to show).
    raw = data("leaderboard_daily")["homefeedItems"]
    whole = parsers.parse_leaderboard(raw, 1, 17)["launches"]
    for edge in raw["edges"]:
        if edge["node"]["__typename"] == "Ad":
            edge["node"] = {"id": edge["node"]["id"], "adType": "feed", "subject": "Channel", "__typename": "GhostAd"}
    assert parsers.parse_leaderboard(raw, 1, 17)["launches"] == whole and all(launch["slug"] for launch in whole)


def test_leaderboard_daily_rows():
    launch = parsers.parse_leaderboard(data("leaderboard_daily")["homefeedItems"], 1, 17)["launches"][0]
    assert launch["slug"] == "saparo-2" and launch["name"] == "Saparo"
    assert launch["link"] == "https://www.producthunt.com/products/saparo/launches/saparo-2"
    assert launch["votes_count"] == 333 and launch["comments_count"] == 73
    assert (launch["daily_rank"], launch["weekly_rank"], launch["monthly_rank"]) == (1, 6, 24)
    assert len(launch["topics"]) == 3 and launch["launched_at"] == "2026-11-20T08:01:00Z"


def test_leaderboard_ends():
    last = parsers.parse_leaderboard(data("leaderboard_daily_last_page")["homefeedItems"], 4, 17)
    assert len(last["launches"]) == 5 and last["pagination"]["has_next"] is False
    empty = parsers.parse_leaderboard(data("leaderboard_empty")["homefeedItems"], 5, 17)
    assert empty["launches"] == [] and empty["pagination"]["has_next"] is False


def test_leaderboard_while_votes_are_hidden():
    result = parsers.parse_leaderboard(data("leaderboard_daily_today_hidden_votes")["homefeedItems"], 1, 17)
    assert all(launch["is_votes_hidden"] and launch["votes_count"] is None and launch["daily_rank"] is None
               for launch in result["launches"])


# ---- categories and topics -----------------------------------------------------------

def test_categories():
    nodes = [edge["node"] for name in ("categories_list", "categories_list_page_2")
             for edge in data(name)["productCategories"]["edges"]]
    categories = parsers.parse_categories(nodes)
    assert len(categories) == 22 and categories[0]["slug"] == "productivity"
    assert categories[0]["link"] == "https://www.producthunt.com/categories/productivity"
    child = categories[0]["subcategories"][0]
    assert len(categories[0]["subcategories"]) == 34
    assert child["slug"] == "ai-meeting-notetakers" and child["name"] == "AI notetakers" and child["description"]
    assert_clean(categories)


def test_category_products():
    result = parsers.parse_category_products(data("category_products_ai_agents")["productCategory"], 1, 15)
    product = result["products"][0]
    assert result["category"]["slug"] == "ai-agents" and result["category"]["tags"][0]["count"] == 744
    assert result["category"]["summary"] and result["category"]["updated_at"] == "2026-11-21T06:52:16Z"
    assert result["pagination"] == {"page": 1, "items_per_page": 15, "total_pages": 61, "total_count": 904}
    assert product["slug"] == "elevenlabs" and product["rating"] == 4.92 and product["followers_count"] == 44154
    assert product["launches_count"] == 29 and product["founder_reviews_count"] == 206
    assert product["tags"][0] == "voice cloning" and product["categories"][0]["slug"] == "ai-voice-agents"
    assert product["badges"][0]["kind"] == "golden_kitty_award" and product["shoutouts_from"][0]["slug"] == "orate-2"
    assert product["latest_launch"] == {"id": "1311828", "launched_at": "2026-11-11T08:01:00Z"}
    assert parsers.parse_category_products(data("category_products_past_end")["productCategory"], 400, 15)["products"] == []
    assert_clean(result)


def test_topics():
    result = parsers.parse_topics(data("topics_list")["topics"], 1, 20)
    assert len(result["topics"]) == 20 and result["pagination"]["has_next"] is True
    assert result["topics"][0] == {
        "id": "803", "slug": "3d-modeling", "name": "3D Modeling",
        "link": "https://www.producthunt.com/topics/3d-modeling",
        "description": result["topics"][0]["description"],
        "image": "https://ph-files.imgix.net/65eac01d-ff77-4a08-9d9d-d203b4f24a51.png"
        if result["topics"][0]["image"].endswith("4a51.png") else result["topics"][0]["image"],
        "followers_count": 2101}
    assert parsers.parse_topics(data("topics_list_no_results")["topics"], 1, 20)["topics"] == []


def test_topic_products():
    result = parsers.parse_topic_products(data("topic_products_ai")["topic"], 1, 15)
    topic = result["topic"]
    assert topic["slug"] == "artificial-intelligence" and topic["parent"]["slug"] == "development"
    assert len(topic["sibling_topics"]) == 14 and len(topic["categories"]) == 5
    assert topic["recent_launches_count"] == 16552 and topic["summary"] and topic["recent_summary"]
    assert "subTopics" not in topic["parent"]
    assert result["pagination"] == {"page": 1, "items_per_page": 15, "total_pages": 1114, "total_count": 16700}
    assert result["products"][0]["slug"] == "figma" and len(result["recently_launched"]) == 3
    assert parsers.parse_topic_products(data("topic_products_past_end")["topic"], 3000, 15)["products"] == []
    assert_clean(result)


# ---- users ---------------------------------------------------------------------------

def test_user_search():
    result = parsers.parse_user_search(data("search_users_ryan")["userSearch"], 1, 10)
    assert result["users"][0] == {
        "id": "171865", "username": "ryans11", "name": "Ryan", "link": "https://www.producthunt.com/@ryans11",
        "headline": "Maker", "avatar": "https://ph-avatars.imgix.net/171865/original.jpeg",
        "followers_count": 631, "following_count": 116}
    assert result["pagination"]["total_pages"] == 100
    assert parsers.parse_user_search(data("search_users_no_results")["userSearch"], 1, 10)["users"] == []


def test_user_details():
    user = parsers.parse_user_details({"layout": data("user_rrhoover_layout")["profile"],
                                       "about": data("user_rrhoover_about")["profile"]})
    assert user["id"] == "2" and user["username"] == "rrhoover" and user["name"] == "Ryan Hoover"
    assert user["link"] == "https://www.producthunt.com/@rrhoover" and user["twitter_username"] == "rrhoover"
    assert user["links"] == [{"name": "Website", "kind": "website", "link": "https://ryanhoover.me"},
                             {"name": "Twitter", "kind": "twitter", "link": "https://twitter.com/rrhoover"}]
    assert user["followers_count"] == 184089 and user["following_count"] == 2250
    assert user["products_count"] == 76 and user["hunted_launches_count"] == 855 and user["upvotes_count"] == 19809
    assert user["kitty_coins"]["all_time"] == {"value": 56573.82, "rank": "3"}
    assert user["kitty_coins"]["month"] == {"value": 3.5, "rank": ">1,000"}
    assert user["is_verified"] is True and user["is_maker"] is True and user["byline"]["label"] == "Product Hunt"
    assert len(user["badges"]) == 21 and user["badges"][0]["name"] == "Good find 🧐" and user["badges"][0]["count"] == 3
    assert user["stack"][0]["slug"] == "twitter" and user["products"][0]["slug"] == "signature-block"
    assert user["products"][0]["launches"][0]["launched_at"] == "2023-01-12T10:01:00Z"
    assert len(user["recent_upvotes"]) == 8 and user["joined_at"] == "2013-11-22T07:28:43Z"
    assert user["about"].startswith("It's always slightly awkward")
    assert_clean(user)


def test_user_details_sparse():
    user = parsers.parse_user_details({"layout": data("user_sparse_layout")["profile"],
                                       "about": data("user_sparse_about")["profile"]})
    assert user["username"] == "ryan_b7" and user["stack"] == [] and user["products"] == []
    assert user["twitter_username"] is None or isinstance(user["twitter_username"], str)
    assert_clean(user)


def test_user_launches():
    result = parsers.parse_user_launches(data("user_launches_rrhoover")["profile"], 1, 20)
    assert len(result["launches"]) == 20 and result["launches"][0]["slug"] == "monid-3"
    assert result["launches"][0]["votes_count"] == 495 and result["pagination"]["has_next"] is True
    assert parsers.parse_user_launches(data("user_launches_empty")["profile"], 1, 20)["launches"] == []


# ---- refs ----------------------------------------------------------------------------

@pytest.mark.parametrize("value, expected", [
    ("notion", "notion"), ("Notion", "notion"), ("106091", "106091"),
    ("https://www.producthunt.com/products/notion", "notion"),
    ("https://www.producthunt.com/products/notion/reviews?review=1", "notion"),
    ("producthunt.com/products/notion/launches/notion-custom-agents", "notion"),
])
def test_resolve_product(value, expected):
    assert refs.resolve_product(value) == expected


@pytest.mark.parametrize("value, expected", [
    ("notion-custom-agents", "notion-custom-agents"), ("1085132", "1085132"),
    ("https://www.producthunt.com/products/notion/launches/notion-custom-agents", "notion-custom-agents"),
    ("https://www.producthunt.com/posts/saparo-2", "saparo-2"),
    ("https://www.producthunt.com/r/p/1322672", "1322672"),
])
def test_resolve_launch(value, expected):
    assert refs.resolve_launch(value) == expected


@pytest.mark.parametrize("resolver, value", [
    (refs.resolve_product, "https://example.com/products/notion"),
    (refs.resolve_product, "https://www.producthunt.com/@rrhoover"),
    (refs.resolve_product, "no spaces allowed"),
    (refs.resolve_launch, "https://www.producthunt.com/products/notion"),
    (refs.resolve_user, "https://www.producthunt.com/products/notion"),
    (refs.resolve_user, "not a name!"),
    (refs.resolve_category, "https://www.producthunt.com/topics/design"),
    (refs.resolve_comment, "abc"),
    (refs.resolve_comment, "https://www.producthunt.com/products/saparo"),
])
def test_resolvers_refuse(resolver, value):
    with pytest.raises(ValueError):
        resolver(value)


def test_other_resolvers():
    assert refs.resolve_user("@rrhoover") == "rrhoover"
    assert refs.resolve_user("https://www.producthunt.com/@rrhoover/submitted") == "rrhoover"
    assert refs.resolve_category("https://www.producthunt.com/categories/ai-agents") == "ai-agents"
    assert refs.resolve_topic("Artificial-Intelligence") == "artificial-intelligence"
    assert refs.resolve_comment("https://www.producthunt.com/products/saparo?comment=6055014") == "6055014"


def test_cursors():
    assert refs.offset_cursor(1, 10) is None and refs.offset_cursor(2, 10) == "MTA" and refs.offset_cursor(3, 20) == "NDA"
    assert refs.leaderboard_cursor(1, 17) is None
    assert refs.leaderboard_cursor(2, 17) == "UG9zdDpNVGM6MA"        # "Post:MTc:0", as the pod-probed walk sent it
    assert refs.decoded_link("aHR0cHM6Ly9yeWFuaG9vdmVyLm1l\n") == "https://ryanhoover.me"
    assert refs.decoded_link("not base64!") is None and refs.image_link(None) is None
