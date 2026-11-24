"""Marshmallow request schemas for every /product-hunt/* route.

ONE param per input (never a sibling `url` / `id` pair):

    product    a product slug (notion), a product id (106091) OR any
               producthunt.com/products/… link
    launch     a launch slug (notion-custom-agents), a launch id (1085132) OR
               a producthunt.com/products/<product>/launches/<launch> link
    username   a username (rrhoover, with or without the @) OR a profile link
    category   a category slug (ai-agents) OR a /categories/… link
    topic      a topic slug (artificial-intelligence) OR a /topics/… link
    comment    a comment id (4824410) OR a comment's link (…?comment=4824410)

The choice params hand api.py the site's own token (refs.py tables). A value
the site does not have is a 400 here, not an unfiltered answer.
"""
from marshmallow import ValidationError, pre_load, validate

from schema_fields import BaseSchema as _SharedBaseSchema
from schema_fields import (ChoiceField, CommaListField, DateField, Flag, PageField, PositiveInt,
                           QueryField, RefField, StrippedString)
from scraper_utils.schema import max_length
from product_hunt import refs
from product_hunt.fetch import MAX_SEARCH_PAGES


class BaseSchema(_SharedBaseSchema):
    """The base of every /product-hunt/* schema."""

    @pre_load
    def empty_is_absent(self, data, **kwargs):
        """An optional param sent empty (`page=`, `featured_only=`, `date=`: a
        form or an automation that sends every field) is the absent param.
        Left in, `page=` / `rating=` / `year=` / `week=` / `month=` / `date=`
        were refused as not a number or a date, and `featured_only=` was read
        as false, the list the caller did not ask for. A required param sent
        empty is still refused."""
        required = {field.data_key or name for name, field in self.fields.items() if field.required}
        return {key: value for key, value in data.items()
                if key in required or not (isinstance(value, str) and not value.strip())}


# The last page each list accepts. api.py ends a list's `next` link on it, so a caller who follows
# the links never meets a 400. A page past a list's real end is an empty page. The longest lists
# seen on 2026-11-23, with every product or launch counted: the Productivity topic 13,205 pages,
# the Productivity category 2,493, the 2026 leaderboard 13,705 and the 2025 one 4,865; Figma's
# reviews 162, its customers 119, a hunter's launches 231. Every cap is above its longest list.
MAX_REVIEW_PAGE = 1000
MAX_LIST_PAGE = 500
MAX_LEADERBOARD_PAGE = 20000
MAX_CATEGORY_PAGE = 5000
MAX_TOPIC_PAGE = 20000
MAX_YEAR = 2100


class ProductRefField(RefField):
    resolver = staticmethod(refs.resolve_product)


class LaunchRefField(RefField):
    resolver = staticmethod(refs.resolve_launch)


class UserRefField(RefField):
    resolver = staticmethod(refs.resolve_user)


class CategoryRefField(RefField):
    resolver = staticmethod(refs.resolve_category)


class TopicRefField(RefField):
    resolver = staticmethod(refs.resolve_topic)


class CommentRefField(RefField):
    resolver = staticmethod(refs.resolve_comment)


def _product():
    return ProductRefField(required=True, metadata={
        "description": "product slug (notion), product id (106091), or a producthunt.com/products/… link"})


def _launch():
    return LaunchRefField(required=True, metadata={
        "description": "launch slug (notion-custom-agents), launch id (1085132), or a launch link"})


def _username():
    return UserRefField(required=True, metadata={
        "description": "username (rrhoover), or a producthunt.com/@username link"})


def _page(max_page, per_page):
    return PageField(max_page=max_page, metadata={"description": f"page number, {per_page} per page (default 1)"})


def max_page_of(schema):
    """The last page a list's schema accepts: where its `next` link has to stop."""
    return next(rule.max for rule in schema().fields["page"].validators if isinstance(rule, validate.Range))


class DefaultedChoice(ChoiceField):
    """A choice whose empty value means its default, as a missing one does
    (StrippedString hands back None for `?sort=`)."""

    def _deserialize(self, value, attr, data, **kwargs):
        value = super()._deserialize(value, attr, data, **kwargs)
        return self.load_default if value is None else value


def _sort(choices, default, description):
    return DefaultedChoice(choices, load_default=default, metadata={"description": description})


def _not_before_first_day(value):
    if value and value < refs.FIRST_LEADERBOARD_DATE:
        raise ValidationError(f"The first leaderboard is the one of {refs.FIRST_LEADERBOARD_DATE}.")


def _featured_only(description):
    return Flag(load_default=True, metadata={"description": description})


def _year(description):
    return PositiveInt(max_value=MAX_YEAR, validate=validate.Range(min=refs.FIRST_LEADERBOARD_YEAR, max=MAX_YEAR),
                       metadata={"description": description})


# ---- products ------------------------------------------------------------------------

class ProductSearchSchema(BaseSchema):
    query = QueryField(metadata={"description": "words to search products for, e.g. notion"})
    page = _page(MAX_SEARCH_PAGES, 10)


class ProductSchema(BaseSchema):
    product = _product()


class ProductReviewsSchema(BaseSchema):
    product = _product()
    page = _page(MAX_REVIEW_PAGE, 10)
    sort = _sort(refs.REVIEW_SORTS, "informative",
                 "informative (default), newest, oldest, highest_rated, lowest_rated")
    type = _sort(refs.REVIEW_TYPES, "all",
                 "all (default), founder (reviews by makers of other products) or personal")
    rating = PositiveInt(max_value=5, metadata={"description": "only reviews with this star rating, 1 to 5"})
    query = StrippedString(load_default=None, validate=max_length(100), metadata={
        "description": "only reviews that mention these words, e.g. offline"})


class ProductLaunchesSchema(BaseSchema):
    product = _product()
    page = _page(MAX_LIST_PAGE, 10)
    sort = _sort(refs.PRODUCT_LAUNCH_SORTS, "DATE", "newest (default) or votes")


class ProductAlternativesSchema(BaseSchema):
    product = _product()
    page = _page(MAX_LIST_PAGE, 10)
    sort = _sort(refs.ALTERNATIVE_SORTS, "most_relevant", "most_relevant (default), highest_rated or recent_launches")


class ProductMakersSchema(BaseSchema):
    product = _product()
    page = _page(MAX_LIST_PAGE, 20)


class ProductAwardsSchema(BaseSchema):
    product = _product()
    page = _page(MAX_LIST_PAGE, 20)


class ProductCustomersSchema(BaseSchema):
    product = _product()
    page = _page(MAX_LIST_PAGE, 10)


# ---- launches ------------------------------------------------------------------------

class LaunchSchema(BaseSchema):
    launch = _launch()


class LaunchCommentsSchema(BaseSchema):
    launch = _launch()
    page = _page(MAX_LIST_PAGE, 20)
    sort = _sort(refs.COMMENT_SORTS, "VOTES", "votes (default), newest or oldest")


class CommentRepliesSchema(BaseSchema):
    comment = CommentRefField(required=True, metadata={
        "description": "comment id (4824410), or a comment's link (…?comment=4824410)"})
    page = _page(MAX_LIST_PAGE, 5)


class LaunchSearchSchema(BaseSchema):
    query = QueryField(metadata={"description": "words to search launches for, e.g. notion"})
    page = _page(MAX_SEARCH_PAGES, 10)
    featured_only = _featured_only("true (default) searches featured launches; false searches every launch")
    topic = StrippedString(load_default=None, validate=max_length(80), metadata={
        "description": "only launches in this topic: a topic name as the answer's `topics` list writes it, "
                       "e.g. Productivity (letter case matters)"})


class _Leaderboard(BaseSchema):
    featured_only = _featured_only("true (default) lists featured launches, as the site's leaderboard does; "
                                   "false lists every launch of the period")
    sort = _sort(refs.LEADERBOARD_SORTS, "rank", "rank (default: the site's own ranking) or votes")
    page = _page(MAX_LEADERBOARD_PAGE, 17)


class DailyLeaderboardSchema(_Leaderboard):
    date = DateField(bound="past", validate=_not_before_first_day, metadata={
        "description": f"the day as YYYY-MM-DD, {refs.FIRST_LEADERBOARD_DATE} or later "
                       "(default: today in Pacific time, the site's own day)"})


class WeeklyLeaderboardSchema(_Leaderboard):
    year = _year("the year, 2013 or later (default: this year)")
    week = PositiveInt(max_value=53, metadata={"description": "ISO week of the year, 1 to 53 (default: this week)"})


class MonthlyLeaderboardSchema(_Leaderboard):
    year = _year("the year, 2013 or later (default: this year)")
    month = PositiveInt(max_value=12, metadata={"description": "month of the year, 1 to 12 (default: this month)"})


class YearlyLeaderboardSchema(_Leaderboard):
    year = _year("the year, 2013 or later (default: this year)")


# ---- categories and topics -----------------------------------------------------------

class CategoriesListSchema(BaseSchema):
    pass


class CategoryProductsSchema(BaseSchema):
    category = CategoryRefField(required=True, metadata={
        "description": "category slug (ai-agents, see categories/list), or a producthunt.com/categories/… link"})
    page = _page(MAX_CATEGORY_PAGE, 15)
    sort = _sort(refs.CATEGORY_SORTS, "highest_rated",
                 "highest_rated (default), most_recent, most_followed, best_rated, recent_launches, trending, top_free")
    featured_only = _featured_only("true (default) lists the products with a featured launch, as the site does; "
                                   "false lists every product of the category")
    tags = CommaListField(upper=False, max_items=5, metadata={
        "description": "only products with every one of these tags, comma-separated, as the answer's "
                       "category.tags writes them, e.g. open source,github"})


class TopicsListSchema(BaseSchema):
    query = StrippedString(load_default=None, validate=max_length(80), metadata={
        "description": "only topics whose name has these words, e.g. design (default: every topic, A to Z)"})
    page = _page(MAX_LIST_PAGE, 20)


class TopicProductsSchema(BaseSchema):
    topic = TopicRefField(required=True, metadata={
        "description": "topic slug (artificial-intelligence, see topics/list), or a producthunt.com/topics/… link"})
    page = _page(MAX_TOPIC_PAGE, 15)
    sort = _sort(refs.TOPIC_SORTS, "highest_rated",
                 "highest_rated (default), most_recent, most_followed, best_rated, recent_launches, oldest, "
                 "most_launches, most_shoutouts")
    featured_only = _featured_only("true (default) lists the products with a featured launch, as the site does; "
                                   "false lists every product of the topic")


# ---- users ---------------------------------------------------------------------------

class UserSearchSchema(BaseSchema):
    query = QueryField(metadata={"description": "name or username to search for, e.g. ryan"})
    page = _page(MAX_SEARCH_PAGES, 10)


class UserSchema(BaseSchema):
    username = _username()


class UserLaunchesSchema(BaseSchema):
    username = _username()
    page = _page(MAX_LIST_PAGE, 20)
