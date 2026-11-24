"""Raw /frontend/graphql answers -> clean dicts for every /product-hunt/* endpoint.

Pure functions, no I/O. Each parser takes the raw object fetch.py returns
(the record or connection inside the answer's `data`) and tolerates missing
keys: a partial answer gives a partial result.

Fixtures (fixtures/, captured 2026-11-21 from www.producthunt.com through
the site's own operations, one answer per file): products "notion" and
"tracknotion" (a product with one launch and no reviews), launches
"notion-custom-agents", "waitfeed-2" (launched that day: votes hidden) and
"product-hunt" (2013), the leaderboards of 2026-11-20 / week 47 / October
2026 / 2025, category "ai-agents", topic "artificial-intelligence", user
"rrhoover" and a user with an empty profile.

How the site writes values:
  * a time is ISO with the Pacific offset ("2026-11-20T00:01:00-08:00"); it
    is returned in UTC;
  * a rank is a string ("1"), a score an integer;
  * for the first 4 hours of a Pacific day a launch's votes are hidden:
    hideVotesCount is true, the scores are 0 and the ranks null;
  * review texts, comment bodies and some descriptions are HTML;
  * an image is an id, its link is https://ph-files.imgix.net/<id>;
  * a profile link is base64; a launch's links are /r/<code> redirects;
  * lists carry ad rows (`__typename: "Ad"`) between the records, and they
    change from call to call: every parser drops them.
"""
from scraper_utils.dates import iso_day, iso_utc
from scraper_utils.text import clean, html_to_text
from scraper_utils.values import as_dict, as_list, g, number, rating, to_int
from product_hunt import refs

_BADGE_KINDS = {
    "TopPostBadge": "top_launch",
    "TopPostTopicBadge": "top_launch_in_topic",
    "TopProductBadge": "top_product",
    "GoldenKittyAwardBadge": "golden_kitty_award",
    "OrbitAwardBadge": "orbit_award",
}


# ---- small pieces --------------------------------------------------------------------

def nodes(connection):
    """The records of a connection ({edges: [{node}]} or {nodes: []}), ad rows left out."""
    connection = as_dict(connection)
    rows = [as_dict(edge).get("node") for edge in as_list(connection.get("edges"))] or as_list(connection.get("nodes"))
    return [row for row in rows if isinstance(row, dict) and row.get("__typename") not in ("Ad", "GhostAd")]


def has_next(connection):
    return bool(g(as_dict(connection), "pageInfo", "hasNextPage", default=False))


def _text(value):
    """A value that may be HTML -> plain text with its line breaks; None for nothing."""
    return html_to_text(value) if isinstance(value, str) else None


def _link(value):
    """A link the site may leave as "" -> the link or None."""
    value = clean(value)
    return refs.absolute(value) if value else None


def _put(out, raw, key, name, convert=None):
    """out[name] = raw[key] (converted) when the answer carries `key` at all."""
    if key in raw:
        out[name] = convert(raw[key]) if convert else raw[key]


def _slug_of(path):
    """'/categories/ai-agents' -> 'ai-agents'."""
    return path.rstrip("/").rsplit("/", 1)[-1] if isinstance(path, str) and "/" in path else None


def parse_topic(raw):
    raw = as_dict(raw)
    slug = raw.get("slug") or _slug_of(raw.get("path"))
    out = {"id": raw.get("id"), "slug": slug, "name": clean(raw.get("name")), "link": refs.topic_link(slug)}
    _put(out, raw, "description", "description", clean)
    _put(out, raw, "imageUuid", "image", refs.image_link)
    _put(out, raw, "followersCount", "followers_count", to_int)
    return out


def parse_category(raw):
    raw = as_dict(raw)
    slug = raw.get("slug") or _slug_of(raw.get("path"))
    out = {"id": raw.get("id"), "slug": slug, "name": clean(raw.get("name")), "link": refs.category_link(slug)}
    _put(out, raw, "description", "description", clean)
    return out


def _tag_counts(raw):
    return [{"name": clean(tag.get("name")), "count": to_int(tag.get("count"))}
            for tag in as_list(raw) if isinstance(tag, dict) and tag.get("name")]


def _byline(raw):
    """What a user chose to show beside the name: a product they make or a label."""
    if not isinstance(raw, dict):
        return None
    product = as_dict(raw.get("product"))
    return {"label": clean(raw.get("label")), "image": refs.image_link(raw.get("imageUuid")),
            "product": _product_stub(product) if product else None}


def parse_user(raw):
    """A user as a row carries it. Keys the answer does not carry are left out."""
    raw = as_dict(raw)
    if not raw.get("id") and not raw.get("username"):
        return None
    username = raw.get("username")
    out = {"id": raw.get("id"), "username": username, "name": clean(raw.get("name")),
           "link": refs.user_link(username)}
    _put(out, raw, "headline", "headline", clean)
    _put(out, raw, "avatarUrl", "avatar", clean)
    _put(out, raw, "isAccountVerified", "is_verified")
    _put(out, raw, "isAmbassador", "is_ambassador")
    _put(out, raw, "followersCount", "followers_count", to_int)
    _put(out, raw, "followingsCount", "following_count", to_int)
    _put(out, raw, "reviewsCount", "reviews_count", to_int)
    _put(out, raw, "selectedByline", "byline", _byline)
    return out


def parse_badge(raw):
    """One badge of a product or launch -> {id, kind, position, period, date, year, category, season, launch}.
    None for a badge the answer names without its values."""
    raw = as_dict(raw)
    if not raw.get("id"):
        return None
    post = as_dict(raw.get("post"))
    launch = None
    if post.get("id"):
        product_slug = g(post, "product", "slug") or g(post, "redirectToProduct", "slug")
        launch = {"id": post.get("id"), "slug": post.get("slug"), "name": clean(post.get("name")),
                  "link": refs.launch_link(post.get("slug"), product_slug)}
    category = raw.get("category") or g(raw, "orbitCategory", "name")
    return {
        "id": raw.get("id"),
        "kind": _BADGE_KINDS.get(raw.get("__typename"), "badge"),
        "name": clean(raw.get("awardName")),
        "position": to_int(raw.get("position")),
        "period": raw.get("period"),
        "date": iso_day(raw.get("date")),
        "year": to_int(raw.get("year")),
        "season": clean(raw.get("season")),
        "category": clean(category),
        "launch": launch,
    }


def _badges(connection):
    return [badge for badge in (parse_badge(node) for node in nodes(connection)) if badge]


# ---- products ------------------------------------------------------------------------

def _product_stub(raw):
    """{id, slug, name, link, logo} of a product a row only names."""
    raw = as_dict(raw)
    slug = raw.get("slug") or _slug_of(raw.get("path"))
    out = {"id": raw.get("id"), "slug": slug}
    _put(out, raw, "name", "name", clean)
    out["link"] = refs.product_link(slug)
    _put(out, raw, "tagline", "tagline", clean)
    _put(out, raw, "logoUuid", "logo", refs.image_link)
    _put(out, raw, "isNoLongerOnline", "is_no_longer_online")
    return out


def _shoutout_source(raw):
    """The launch a product's team gave a shoutout from."""
    post = as_dict(as_dict(raw).get("fromPost"))
    if not post.get("id"):
        return None
    product_slug = g(post, "product", "slug")
    return {"id": post.get("id"), "slug": post.get("slug"), "name": clean(post.get("name")),
            "link": refs.launch_link(post.get("slug"), product_slug),
            "thumbnail": refs.image_link(post.get("thumbnailImageUuid")),
            "product": _product_stub(post.get("product")) if post.get("product") else None}


def parse_product_card(raw):
    """A product as a list row carries it (search, category, topic, alternatives, customers).
    Keys the answer does not carry are left out."""
    raw = as_dict(raw)
    out = _product_stub(raw)
    _put(out, raw, "description", "description", clean)
    _put(out, raw, "reviewsRating", "rating", rating)
    _put(out, raw, "reviewsCount", "reviews_count", to_int)
    _put(out, raw, "founderReviewsCount", "founder_reviews_count", to_int)
    _put(out, raw, "followersCount", "followers_count", to_int)
    _put(out, raw, "postsCount", "launches_count", to_int)
    _put(out, raw, "isTopProduct", "is_top_product")
    if "categories" in raw:
        out["categories"] = [parse_category(category) for category in as_list(raw["categories"])]
    if "tags" in raw:
        out["tags"] = [clean(tag) for tag in as_list(raw["tags"]) if clean(tag)]
    if "badges" in raw:
        out["badges"] = _badges(raw["badges"])
    if "founderShoutouts" in raw:
        out["shoutouts_from"] = [source for source in map(_shoutout_source, as_list(raw["founderShoutouts"])) if source]
    if "mediaImages" in raw:
        out["images"] = [refs.image_link(image.get("imageUuid")) for image in as_list(raw["mediaImages"])
                         if isinstance(image, dict) and image.get("imageUuid")]
    if "latestLaunch" in raw:
        latest = as_dict(raw["latestLaunch"])
        out["latest_launch"] = {"id": latest.get("id"), "launched_at": iso_utc(latest.get("scheduledAt"))} if latest else None
    structured = as_dict(raw.get("structuredData"))
    if structured:
        out.setdefault("description", clean(structured.get("description")))
        out["screenshots"] = [image for image in map(_plain_image, as_list(structured.get("screenshot"))) if image]
        out["top_makers"] = _listed_makers(structured)
        out["created_at"] = iso_utc(structured.get("datePublished"))
        out["updated_at"] = iso_utc(structured.get("dateModified"))
    return out


def _pagination(page, page_size, total_pages=None, total_count=None, more=None):
    block = {"page": page, "items_per_page": page_size, "total_pages": total_pages, "total_count": total_count}
    if more is not None:
        block["has_next"] = bool(more)
    return block


def _pages(total, page_size):
    return -(-total // page_size) if total else 0


def parse_product_search(raw, page, page_size):
    """The `productSearch` connection -> {products, pagination}. The site publishes the number of
    pages, not of results."""
    raw = as_dict(raw)
    return {
        "products": [parse_product_card(node) for node in nodes(raw)],
        "pagination": _pagination(page, page_size, total_pages=to_int(raw.get("pagesCount")) or 0, more=has_next(raw)),
    }


def _review_tags(raw, kind):
    return [{"id": tag.get("id"), "name": clean(tag.get("name")), "count": to_int(tag.get("count"))}
            for tag in as_list(raw) if isinstance(tag, dict) and tag.get("type") == kind]


def _media(raw):
    out = []
    for item in as_list(raw):
        if not isinstance(item, dict):
            continue
        meta = as_dict(item.get("metadata"))
        out.append({
            "id": item.get("id"),
            "type": item.get("mediaType"),
            "image": refs.image_link(item.get("imageUuid")),
            "width": to_int(item.get("originalWidth")),
            "height": to_int(item.get("originalHeight")),
            "video_link": clean(meta.get("url")),
            "video_platform": clean(meta.get("platform")),
            "video_id": clean(meta.get("videoId")),
        })
    return out


def _forum_thread(raw):
    raw = as_dict(raw)
    return {
        "id": raw.get("id"),
        "title": clean(raw.get("title")),
        "link": refs.absolute(raw.get("path")),
        "preview": _text(raw.get("descriptionPreview")),
        "votes_count": to_int(g(raw, "commentable", "votesCount")),
        "comments_count": to_int(raw.get("commentsCount")),
        "is_featured": raw.get("isFeatured"),
        "is_pinned": raw.get("isPinned"),
        "user": parse_user(raw.get("user")),
        "created_at": iso_utc(raw.get("createdAt")),
    }


def _plain_image(link):
    """An image link without the resizing query the site adds to it."""
    link = clean(link)
    return link.split("?", 1)[0] if link else None


def _listed_makers(structured):
    """The makers the product page names (its first three), as {name, link, avatar}."""
    return [{"name": clean(author.get("name")), "link": clean(author.get("url")), "avatar": _plain_image(author.get("image"))}
            for author in as_list(as_dict(structured).get("author")) if isinstance(author, dict) and author.get("name")]


def parse_product(parts):
    """fetch_product's {"layout", "about"} -> one product record. `about` (the page's first tab)
    adds the media, the recent launches and the forum threads; without it those are null."""
    raw = as_dict(as_dict(parts).get("layout"))
    about = as_dict(as_dict(parts).get("about"))
    slug = raw.get("slug")
    latest = as_dict(raw.get("latestLaunch"))
    structured = as_dict(raw.get("structuredData"))
    tags = raw.get("proConTags")
    forum = as_dict(about.get("discussionForum") or raw.get("discussionForum"))
    social = {name: _link(raw.get(key)) for name, key in (
        ("twitter", "twitterUrl"), ("linkedin", "linkedinUrl"), ("facebook", "facebookUrl"),
        ("instagram", "instagramUrl"), ("threads", "threadsUrl"), ("github", "githubUrl"),
        ("medium", "mediumUrl"), ("angellist", "angellistUrl"))}
    return {
        "id": raw.get("id"),
        "slug": slug,
        "name": clean(raw.get("name")),
        "link": refs.product_link(slug),
        "tagline": clean(raw.get("tagline")),
        "description": _text(raw.get("description")),
        "logo": refs.image_link(raw.get("logoUuid")),
        "platform": clean(structured.get("operatingSystem")),
        "application_category": clean(structured.get("applicationCategory")),
        "website": _link(raw.get("websiteUrl")),
        "website_domain": clean(g(latest, "product", "websiteDomain") or raw.get("cleanUrl")),
        "social": social,
        "app_links": {"ios": _link(raw.get("iosUrl")), "android": _link(raw.get("androidUrl"))},
        "mcp_servers": [clean(link) for link in as_list(raw.get("mcpServerUrls")) if clean(link)],
        "rating": rating(raw.get("reviewsRating")),
        "reviews_count": to_int(raw.get("reviewsCount")),
        "founder_reviews_count": to_int(raw.get("founderDetailedReviewsCount")),
        "followers_count": to_int(raw.get("followersCount")),
        "launches_count": to_int(raw.get("postsCount")),
        "awards_count": to_int(g(raw, "badges", "totalCount")),
        "alternatives_count": to_int(g(raw, "alternatives", "totalCount")),
        "customers_count": to_int(g(raw, "customers", "totalCount")),
        "built_with_count": to_int(raw.get("addonsCount")),
        "is_top_product": raw.get("isTopProduct"),
        "is_claimed": g(latest, "product", "isClaimed"),
        "is_no_longer_online": raw.get("isNoLongerOnline"),
        "was_in_y_combinator": raw.get("wasInYCombinator"),
        "employee_size": clean(raw.get("employeeSize")) if isinstance(raw.get("employeeSize"), str) else raw.get("employeeSize"),
        "funding_amount": raw.get("fundingAmount"),
        "categories": [parse_category(category) for category in as_list(raw.get("categories"))],
        "pros": _review_tags(tags, "Positive"),
        "cons": _review_tags(tags, "Negative"),
        "review_questions": [{"id": question.get("id"), "category": clean(question.get("category")),
                              "question": clean(question.get("question"))}
                             for question in as_list(raw.get("reviewQuestions")) if isinstance(question, dict)],
        "latest_launch": parse_launch(latest) if latest else None,
        "recent_launches": [parse_launch(node) for node in nodes(about.get("posts"))] if about else None,
        "media": _media(about.get("media")) if about else None,
        "screenshots": [image for image in map(_plain_image, as_list(structured.get("screenshot"))) if image],
        "top_makers": _listed_makers(structured),
        "awards": _badges(raw.get("goldenKittyBadges")) + _badges(raw.get("orbitAwardBadges")) + _badges(raw.get("awards")),
        "alternatives": [parse_product_card(node.get("product")) for node in nodes(raw.get("alternatives"))
                         if node.get("product")],
        "forum": {
            "link": refs.absolute(forum.get("path")),
            "threads_count": to_int(g(forum, "threads", "totalCount")),
            "threads": [_forum_thread(node) for node in nodes(forum.get("threads"))],
        } if forum else None,
        "first_launched_at": iso_utc(g(raw, "firstPost", "createdAt")),
        "created_at": iso_utc(structured.get("datePublished")),
        "updated_at": iso_utc(structured.get("dateModified")),
    }


def _product_of(raw):
    """The product a sub-list belongs to, as its answer names it."""
    raw = as_dict(raw)
    out = _product_stub(raw)
    _put(out, raw, "reviewsRating", "rating", rating)
    _put(out, raw, "followersCount", "followers_count", to_int)
    _put(out, raw, "postsCount", "launches_count", to_int)
    _put(out, raw, "isClaimed", "is_claimed")
    return out


def parse_review(raw, product_slug=None):
    raw = as_dict(raw)
    structured = as_dict(raw.get("structuredData"))
    slug = g(raw, "product", "slug") or product_slug
    link = clean(structured.get("url")) or (f"{refs.product_link(slug)}/reviews?review={raw.get('id')}" if slug else None)
    from_post = as_dict(raw.get("fromPost"))
    return {
        "id": raw.get("id"),
        "link": link,
        "type": raw.get("reviewType"),
        "rating": to_int(raw.get("overallRating")),
        "ratings": {
            "ease_of_use": to_int(raw.get("easeOfUseRating")),
            "reliability": to_int(raw.get("reliabilityRating")),
            "value_for_money": to_int(raw.get("valueForMoneyRating")),
            "customization": to_int(raw.get("customizationRating")),
        },
        "pros": _text(raw.get("positiveFeedback")),
        "cons": _text(raw.get("negativeFeedback")),
        "alternatives_considered": _text(raw.get("alternativesFeedback")),
        "overall_experience": _text(raw.get("overallExperience")),
        "answers": [{"question": clean(g(answer, "question", "question")), "answer": _text(answer.get("answer"))}
                    for answer in as_list(raw.get("questionAnswers")) if isinstance(answer, dict)],
        "selected_pros": [clean(tag.get("name")) for tag in as_list(raw.get("selectedPros")) if isinstance(tag, dict)],
        "selected_cons": [clean(tag.get("name")) for tag in as_list(raw.get("selectedCons")) if isinstance(tag, dict)],
        "alternative_products": [_product_stub(product) for product in as_list(raw.get("alternativeProducts"))
                                 if isinstance(product, dict)],
        "from_launch": {"id": from_post.get("id"), "product": _product_stub(from_post.get("product"))}
        if from_post.get("id") else None,
        "votes_count": to_int(raw.get("votesCount")),
        "views_count": to_int(raw.get("impressionCount")),
        "comments_count": to_int(raw.get("commentsCount")),
        "comments": [parse_comment(node) for node in nodes(raw.get("threads"))],
        "user": parse_user(raw.get("user")),
        "created_at": iso_utc(raw.get("createdAt")),
        "updated_at": iso_utc(structured.get("dateModified")),
    }


def parse_reviews(raw, page, page_size):
    """The Product of the reviews call -> {product, reviews, pagination}."""
    raw = as_dict(raw)
    connection = as_dict(raw.get("detailedReviews"))
    total = to_int(connection.get("totalCount")) or 0
    return {
        "product": _product_of(raw),
        "reviews": [parse_review(node, raw.get("slug")) for node in nodes(connection)],
        "pagination": _pagination(page, page_size, _pages(total, page_size), total),
    }


def parse_product_launches(raw, page, page_size):
    raw = as_dict(raw)
    connection = raw.get("posts")
    return {
        "product": _product_of(raw),
        "launches": [parse_launch(node) for node in nodes(connection)],
        "pagination": _pagination(page, page_size, more=has_next(connection)),
    }


def _top_picks(summary):
    """The site's picks among the alternatives, each with why it was picked."""
    summary = as_dict(summary)
    details = {detail.get("slug"): detail for detail in as_list(summary.get("details")) if isinstance(detail, dict)}
    picks = []
    for pick in as_list(summary.get("topPicks")):
        if not isinstance(pick, dict):
            continue
        detail = as_dict(details.get(pick.get("slug")))
        picks.append({
            "product": parse_product_card({**as_dict(detail.get("product")), **as_dict(pick.get("product"))}),
            "considerations": [clean(text) for text in as_list(pick.get("considerations")) if clean(text)],
            "why_choose": clean(detail.get("whyChoose")),
            "best_for": clean(detail.get("bestFor")),
            "standout_features": [clean(text) for text in as_list(detail.get("standoutFeatures")) if clean(text)],
        })
    return picks


def parse_alternatives(raw, page, page_size):
    raw = as_dict(raw)
    connection = raw.get("alternatives")
    summary = as_dict(raw.get("alternativesSummary"))
    return {
        "product": _product_of(raw),
        "introduction": clean(summary.get("introduction")),
        "description": _text(raw.get("alternativesMarkdownDescription")),
        "top_picks": _top_picks(summary),
        "tags": _tag_counts(raw.get("alternativeTags")),
        "alternatives": [parse_product_card(node.get("product")) for node in nodes(connection) if node.get("product")],
        "pagination": _pagination(page, page_size, more=has_next(connection)),
    }


def parse_makers(raw, page, page_size):
    raw = as_dict(raw)
    connection = raw.get("makers")
    makers = []
    for node in nodes(connection):
        maker = parse_user(node)
        if maker:
            maker["recent_launches"] = [_launch_stub(post) for post in nodes(node.get("madePosts"))]
            makers.append(maker)
    return {
        "product": _product_of(raw),
        "makers": makers,
        "pagination": _pagination(page, page_size, more=has_next(connection)),
    }


def parse_awards(raw, page, page_size):
    raw = as_dict(raw)
    connection = raw.get("badges")
    return {
        "product": _product_of(raw),
        "awards_count": to_int(g(raw, "badgesForStats", "totalCount")),
        "awards": _badges(connection),
        "pagination": _pagination(page, page_size, more=has_next(connection)),
    }


def parse_customers(raw, page, page_size):
    """The products whose makers say they use this one, each with the note they left."""
    raw = as_dict(raw)
    connection = as_dict(raw.get("detailedReviews"))
    total = to_int(connection.get("totalCount")) or 0
    customers = []
    for node in nodes(connection):
        from_post = as_dict(node.get("fromPost"))
        customers.append({
            "id": node.get("id"),
            "note": _text(node.get("shoutoutNote")),
            "product": parse_product_card(from_post.get("product")) if from_post.get("product") else None,
            "launch_id": from_post.get("id"),
            "user": parse_user(node.get("user")),
        })
    return {
        "product": _product_of(raw),
        "customers": customers,
        "pagination": _pagination(page, page_size, _pages(total, page_size), total),
    }


# ---- launches ------------------------------------------------------------------------

def _launch_stub(raw):
    raw = as_dict(raw)
    product_slug = g(raw, "product", "slug") or g(raw, "redirectToProduct", "slug")
    out = {"id": raw.get("id"), "slug": raw.get("slug"), "name": clean(raw.get("name")),
           "link": refs.launch_link(raw.get("slug"), product_slug)}
    _put(out, raw, "tagline", "tagline", clean)
    _put(out, raw, "thumbnailImageUuid", "thumbnail", refs.image_link)
    return out


def _votes(raw, key):
    """A score, or None while the site hides the votes (it sends 0 then)."""
    return None if raw.get("hideVotesCount") else to_int(raw.get(key))


def parse_launch(raw):
    """A launch as a list row carries it (leaderboards, a product's launches, a user's hunts).
    Keys the answer does not carry are left out."""
    raw = as_dict(raw)
    out = _launch_stub(raw)
    product = as_dict(raw.get("product") or raw.get("redirectToProduct"))
    if product:
        out["product"] = parse_product_card(product)
    _put(out, raw, "launchNumber", "launch_number", to_int)
    if "latestScore" in raw:
        out["votes_count"] = _votes(raw, "latestScore")
    if "launchDayScore" in raw:
        out["launch_day_votes_count"] = _votes(raw, "launchDayScore")
    _put(out, raw, "hideVotesCount", "is_votes_hidden")
    _put(out, raw, "commentsCount", "comments_count", to_int)
    _put(out, raw, "dailyRank", "daily_rank", to_int)
    _put(out, raw, "weeklyRank", "weekly_rank", to_int)
    _put(out, raw, "monthlyRank", "monthly_rank", to_int)
    _put(out, raw, "launchState", "state", clean)
    if "shortenedUrl" in raw:
        out["visit_link"] = refs.absolute(raw.get("shortenedUrl"))
    if "primaryLink" in raw:
        out["primary_link"] = _link(g(raw, "primaryLink", "url"))
    if "mcpServerUrls" in raw:
        out["mcp_servers"] = [clean(link) for link in as_list(raw["mcpServerUrls"]) if clean(link)]
    if "topics" in raw or "contestTopics" in raw:
        out["topics"] = [parse_topic(node) for node in nodes(raw.get("topics") or raw.get("contestTopics"))]
    if "badges" in raw:
        out["badges"] = _badges(raw["badges"])
    _put(out, raw, "createdAt", "launched_at", iso_utc)
    if "createdAt" not in raw:
        _put(out, raw, "scheduledAt", "launched_at", iso_utc)
    _put(out, raw, "featuredAt", "featured_at", iso_utc)
    _put(out, raw, "updatedAt", "updated_at", iso_utc)
    return out


def _built_with(raw):
    """The tools a launch's makers say they built it with, each with their note."""
    out = []
    for item in as_list(raw):
        if isinstance(item, dict) and item.get("product"):
            out.append({"id": item.get("id"), "note": _text(item.get("shoutoutNote")),
                        "product": _product_stub(item.get("product"))})
    return out


def parse_launch_details(raw):
    """The Post of the launch page -> one launch record."""
    raw = as_dict(raw)
    product = as_dict(raw.get("product"))
    product_slug = product.get("slug")
    hunter = parse_user(raw.get("user"))
    tags = product.get("proConTags")
    return {
        "id": raw.get("id"),
        "slug": raw.get("slug"),
        "name": clean(raw.get("name")),
        "link": clean(raw.get("url")) or refs.launch_link(raw.get("slug"), product_slug),
        "tagline": clean(raw.get("tagline")),
        "description": _text(raw.get("description")),
        "thumbnail": refs.image_link(raw.get("thumbnailImageUuid")),
        "website": _link(product.get("websiteUrl")) or _link(g(raw, "primaryLink", "url")),
        "primary_link": _link(g(raw, "primaryLink", "url")),
        "links": [{"name": clean(link.get("storeName")), "domain": clean(link.get("websiteName")),
                   "link": refs.absolute(link.get("redirectPath"))}
                  for link in as_list(raw.get("links")) if isinstance(link, dict)],
        "mcp_servers": [clean(link) for link in as_list(raw.get("mcpServerUrls")) if clean(link)],
        "pricing": clean(raw.get("pricingType")),
        "state": clean(raw.get("launchState")),
        "votes_count": _votes(raw, "latestScore"),
        "launch_day_votes_count": _votes(raw, "launchDayScore"),
        "is_votes_hidden": raw.get("hideVotesCount"),
        "comments_count": to_int(raw.get("commentsCount")),
        "daily_rank": to_int(raw.get("dailyRank")),
        "weekly_rank": to_int(raw.get("weeklyRank")),
        "is_featured": raw.get("featured"),
        "is_top_launch": raw.get("isTopLaunch"),
        "is_archived": raw.get("isArchived"),
        "is_available": raw.get("isAvailable"),
        "product": {
            **parse_product_card(product),
            "website_domain": clean(product.get("websiteDomain") or product.get("cleanUrl")),
            "is_claimed": product.get("isClaimed"),
            "reviewers_count": to_int(product.get("reviewersCount")),
            "pros": _review_tags(tags, "Positive"),
            "cons": _review_tags(tags, "Negative"),
            "first_launched_at": iso_utc(g(product, "firstPost", "createdAt")),
        } if product else None,
        "hunter": hunter,
        "makers": [maker for maker in map(parse_user, as_list(raw.get("makers"))) if maker],
        "topics": [parse_topic(node) for node in nodes(raw.get("topics"))],
        "media": _media(raw.get("media")),
        "built_with": _built_with(raw.get("detailedReviews")),
        "badges": _badges(raw.get("badges")),
        "launched_at": iso_utc(raw.get("createdAt")),
        "featured_at": iso_utc(raw.get("featuredAt")),
        "scheduled_at": iso_utc(raw.get("scheduledAt")),
        "updated_at": iso_utc(raw.get("updatedAt")),
    }


def parse_comment(raw):
    """A comment with the replies the answer carries under it (the site nests them three deep)."""
    raw = as_dict(raw)
    replies = as_dict(raw.get("replies"))
    return {
        "id": raw.get("id"),
        "link": clean(raw.get("url")) or refs.absolute(raw.get("path")),
        "parent_id": g(raw, "parent", "id"),
        "text": _text(raw.get("bodyHtml") or raw.get("body")),
        "votes_count": to_int(raw.get("votesCount")),
        "replies_count": to_int(raw.get("repliesCount")),
        "is_pinned": bool(raw.get("isPinned") or raw.get("isSticky")),
        "badges": [clean(badge) for badge in as_list(raw.get("badges")) if clean(badge)],
        "user": parse_user(raw.get("user")),
        "created_at": iso_utc(raw.get("createdAt")),
        "replies": [parse_comment(node) for node in nodes(replies)],
        "has_more_replies": has_next(replies),
    }


def parse_comments(raw, page, page_size):
    """The Post of the comments call -> {launch, comments, pagination}. `total_count` counts the
    threads; the launch's comments_count counts the replies too."""
    raw = as_dict(raw)
    connection = as_dict(raw.get("threads"))
    total = to_int(connection.get("totalCount")) or 0
    launch = _launch_stub(raw)
    launch["comments_count"] = to_int(raw.get("commentsCount"))
    launch["launched_at"] = iso_utc(raw.get("createdAt"))
    return {
        "launch": launch,
        "comments": [parse_comment(node) for node in nodes(connection)],
        "pagination": _pagination(page, page_size, _pages(total, page_size), total),
    }


def parse_replies(raw, page, page_size):
    """The Comment of the replies call -> {comment, replies, pagination}."""
    raw = as_dict(raw)
    connection = as_dict(raw.get("replies"))
    total = to_int(connection.get("totalCount")) or 0
    comment = parse_comment(raw)
    replies = comment.pop("replies")
    comment.pop("has_more_replies")
    return {
        "comment": comment,
        "replies": replies,
        "pagination": _pagination(page, page_size, _pages(total, page_size), total),
    }


def parse_launch_search(raw, page, page_size):
    """The `postSearch` connection -> {launches, topics, pagination}. `topics` are the topics of
    the matching launches with their counts: the values the `topic` filter takes."""
    raw = as_dict(raw)
    topics = [{"id": g(item, "topic", "id"), "name": clean(g(item, "topic", "name")), "count": to_int(item.get("count"))}
              for item in as_list(g(raw, "aggregations", "topics")) if isinstance(item, dict)]
    return {
        "launches": [parse_launch(node) for node in nodes(raw)],
        "topics": topics,
        "pagination": _pagination(page, page_size, total_pages=to_int(raw.get("pagesCount")) or 0, more=has_next(raw)),
    }


def parse_leaderboard(raw, page, page_size):
    """The `homefeedItems` connection -> {launches, pagination}. A page is `page_size` launches:
    the ad rows are dropped, and so is a launch past the size (the next page starts there)."""
    launches = [parse_launch(node) for node in nodes(raw)][:page_size]
    return {"launches": launches, "pagination": _pagination(page, page_size, more=has_next(raw))}


# ---- categories and topics -----------------------------------------------------------

def parse_categories(raw_nodes):
    """fetch_categories' nodes -> every top category with its subcategories."""
    categories = []
    for raw in as_list(raw_nodes):
        if not isinstance(raw, dict):
            continue
        category = parse_category(raw)
        category["subcategories"] = [parse_category(child) for child in nodes(raw.get("subCategories"))]
        categories.append(category)
    return categories


def _summary(raw):
    return _text(g(as_dict(raw), "summary"))


def parse_category_products(raw, page, page_size):
    raw = as_dict(raw)
    connection = as_dict(raw.get("products"))
    total = to_int(connection.get("totalCount")) or 0
    category = parse_category(raw)
    category["summary"] = _summary(raw.get("aiSummary"))
    category["tags"] = _tag_counts(raw.get("categoryTags"))
    category["updated_at"] = iso_utc(g(raw, "snapshot", "lastUpdatedAt"))
    return {
        "category": category,
        "products": [parse_product_card(node) for node in nodes(connection)],
        "pagination": _pagination(page, page_size, _pages(total, page_size), total),
    }


def parse_topics(raw, page, page_size):
    """The `topics` connection -> {topics, pagination}."""
    return {"topics": [parse_topic(node) for node in nodes(raw)],
            "pagination": _pagination(page, page_size, more=has_next(raw))}


def parse_topic_products(raw, page, page_size):
    raw = as_dict(raw)
    connection = as_dict(raw.get("products"))
    total = to_int(connection.get("totalCount")) or 0
    topic = parse_topic(raw)
    parent = as_dict(raw.get("parent"))
    topic["summary"] = _summary(raw.get("aiSummary"))
    topic["recent_summary"] = _summary(raw.get("recentSummary"))
    topic["tags"] = _tag_counts(raw.get("categoryTags"))
    topic["categories"] = [parse_category(category) for category in as_list(raw.get("categories"))]
    topic["parent"] = parse_topic(parent) if parent else None
    topic["subtopics"] = [parse_topic(child) for child in as_list(raw.get("subTopics")) if isinstance(child, dict)]
    topic["sibling_topics"] = [parse_topic(child) for child in as_list(parent.get("subTopics")) if isinstance(child, dict)]
    topic["recent_launches_count"] = to_int(g(raw, "recentLaunches", "totalCount"))
    return {
        "topic": topic,
        "recently_launched": [parse_product_card(product) for product in as_list(g(raw, "recentSummary", "products"))
                              if isinstance(product, dict)],
        "products": [parse_product_card(node) for node in nodes(connection)],
        "pagination": _pagination(page, page_size, _pages(total, page_size), total),
    }


# ---- users ---------------------------------------------------------------------------

def parse_user_search(raw, page, page_size):
    raw = as_dict(raw)
    return {
        "users": [user for user in map(parse_user, nodes(raw)) if user],
        "pagination": _pagination(page, page_size, total_pages=to_int(raw.get("pagesCount")) or 0, more=has_next(raw)),
    }


def _kitty_coins(raw):
    raw = as_dict(raw)
    if not raw:
        return None
    return {"value": number(g(raw, "kittyCoin", "value")), "rank": clean(raw.get("rank"))}


def _made_product(raw):
    product = _product_stub(raw)
    product["launches"] = [_launch_stub({**post, "product": post.get("product") or {"slug": raw.get("slug")}})
                           | {"launched_at": iso_utc(post.get("createdAt"))} for post in nodes(raw.get("makerPosts"))]
    product["created_at"] = iso_utc(raw.get("createdAt"))
    return product


def parse_user_details(parts):
    """fetch_user's {"layout", "about"} -> one profile. `about` (the profile's first tab) adds the
    bio, links, badges, made products and recent upvotes; without it those are null."""
    raw = as_dict(as_dict(parts).get("layout"))
    about = as_dict(as_dict(parts).get("about"))
    username = raw.get("username")
    links = [{"name": clean(link.get("name")), "kind": clean(link.get("kind")), "link": refs.decoded_link(link.get("encodedUrl"))}
             for link in as_list(about.get("links")) if isinstance(link, dict)]
    badges = [{"kind": group.get("awardKind"), "name": clean(g(group, "award", "name")),
               "description": clean(g(group, "award", "description")),
               "image": refs.image_link(g(group, "award", "imageUuid")), "count": to_int(group.get("badgesCount"))}
              for group in as_list(about.get("badgeGroups")) if isinstance(group, dict)]
    twitter = clean(raw.get("twitterUsername"))
    return {
        "id": raw.get("id"),
        "username": username,
        "name": clean(raw.get("name")),
        "link": refs.user_link(username),
        "headline": clean(raw.get("headline")),
        "about": _text(about.get("about")) if about else None,
        "avatar": clean(raw.get("avatarUrl")),
        "header_image": refs.image_link(raw.get("headerUuid")),
        "twitter_username": twitter,
        "links": links if about else None,
        "is_verified": raw.get("isAccountVerified"),
        "is_maker": raw.get("isMaker"),
        "followers_count": to_int(raw.get("followersCount")),
        "following_count": to_int(raw.get("followingsCount")),
        "products_count": to_int(raw.get("productsCount")),
        "hunted_launches_count": to_int(raw.get("submittedPostsCount")),
        "upvotes_count": to_int(about.get("votesCount")),
        "reviews_count": to_int(raw.get("reviewsCount")),
        "collections_count": to_int(raw.get("collectionsCount")),
        "stacks_count": to_int(raw.get("stacksCount")),
        "badges_count": to_int(about.get("badgesCount")),
        "streak_days": to_int(g(raw, "visitStreak", "duration")),
        "kitty_coins": {
            "all_time": _kitty_coins(raw.get("kittyCoinAllTime")),
            "year": _kitty_coins(raw.get("kittyCoinYear")),
            "month": _kitty_coins(raw.get("kittyCoinMonth")),
        },
        "byline": _byline(raw.get("selectedByline")),
        "badges": badges if about else None,
        "stack": [_product_stub(node.get("product")) for node in nodes(raw.get("stacks")) if node.get("product")],
        "products": [_made_product(node) for node in nodes(about.get("newProducts"))] if about else None,
        "recent_upvotes": [parse_launch(node) for node in nodes(about.get("votedPosts"))] if about else None,
        "joined_at": iso_utc(about.get("createdAt")),
    }


def parse_user_launches(raw, page, page_size):
    """The User of the hunted-launches call -> {launches, pagination}."""
    connection = as_dict(raw).get("submittedPosts")
    return {"launches": [parse_launch(node) for node in nodes(connection)],
            "pagination": _pagination(page, page_size, more=has_next(connection))}
