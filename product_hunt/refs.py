"""Reference resolvers, link builders and the value tables for /product-hunt/*.

ONE param per input: each resolver takes what a caller pastes (a bare slug,
a numeric id, or any producthunt.com link of that record) and returns the
value the site's own call takes. A resolver raises ValueError with a message
for the caller.

What identifies a record (measured 2026-11-21):
  product   slug ("notion") or numeric id ("106091"); the site reads both
            from the same variable. Slugs are lower case ("Notion" is unknown).
  launch    slug ("notion-custom-agents") or numeric id ("1085132"), the same
            way. Its page is /products/<product slug>/launches/<launch slug>;
            /posts/<slug> is the older address of the same page.
  user      username ("rrhoover"), any letter case; the page is /@rrhoover.
  category  slug ("ai-agents"), page /categories/ai-agents.
  topic     slug ("artificial-intelligence"), page /topics/artificial-intelligence.
  comment   numeric id; a comment's link is <page>?comment=<id>.
"""
import base64
import re
from urllib.parse import parse_qs, urlsplit

SITE = "https://www.producthunt.com"
IMAGE_HOST = "https://ph-files.imgix.net"

_HOST_RE = re.compile(r"^(?:www\.)?producthunt\.com$", re.I)
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,119}$")
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{1,60}$")
_ID_RE = re.compile(r"^[0-9]{1,12}$")

# ---- the value tables: {the value a caller types: the site's token} -----------------

REVIEW_SORTS = {"informative": "informative", "newest": "newest", "oldest": "oldest",
                "highest_rated": "highest_rated", "lowest_rated": "lowest_rated"}
REVIEW_TYPES = ["all", "founder", "personal"]
PRODUCT_LAUNCH_SORTS = {"newest": "DATE", "votes": "VOTES"}
ALTERNATIVE_SORTS = ["most_relevant", "highest_rated", "recent_launches"]
COMMENT_SORTS = {"votes": "VOTES", "oldest": "DATE", "newest": "DATE_DESC"}
LEADERBOARD_SORTS = ["rank", "votes"]
CATEGORY_SORTS = ["highest_rated", "most_recent", "most_followed", "best_rated", "recent_launches", "trending",
                  "top_free"]
TOPIC_SORTS = {"highest_rated": "highest_rated", "most_recent": "most_recent", "most_followed": "most_followed",
               "best_rated": "best_rated", "recent_launches": "most_recent_launch", "oldest": "oldest",
               "most_launches": "posts_count", "most_shoutouts": "most_shoutouts"}

# The first day the site has a leaderboard for (2013-11-20 is empty, 2013-11-27 has 15 launches).
FIRST_LEADERBOARD_DATE = "2013-11-27"
FIRST_LEADERBOARD_YEAR = 2013


# ---- links ---------------------------------------------------------------------------

def absolute(path):
    """A site path ("/products/notion") -> its full link; a full link stays; None for nothing."""
    if not path or not isinstance(path, str):
        return None
    if path.startswith("http://") or path.startswith("https://"):
        return path
    return SITE + (path if path.startswith("/") else "/" + path)


def product_link(slug):
    return f"{SITE}/products/{slug}" if slug else None


def launch_link(slug, product_slug=None):
    """The launch's page; without the product's slug, the older /posts/ address of the same page."""
    if not slug:
        return None
    return f"{SITE}/products/{product_slug}/launches/{slug}" if product_slug else f"{SITE}/posts/{slug}"


def user_link(username):
    return f"{SITE}/@{username}" if username else None


def category_link(slug):
    return f"{SITE}/categories/{slug}" if slug else None


def topic_link(slug):
    return f"{SITE}/topics/{slug}" if slug else None


def image_link(uuid):
    """The site keeps an image as an id ("ff3e…d88.png", sometimes with a folder in front) -> its link."""
    if not uuid or not isinstance(uuid, str):
        return None
    return uuid if uuid.startswith("http") else f"{IMAGE_HOST}/{uuid.lstrip('/')}"


def decoded_link(encoded):
    """A profile link as the site sends it (base64, with a line break) -> the link; None for junk."""
    if not encoded or not isinstance(encoded, str):
        return None
    try:
        link = base64.b64decode(encoded.strip()).decode("utf-8").strip()
    except (ValueError, UnicodeDecodeError):
        return None
    return link if link.startswith("http") else None


# ---- cursors -------------------------------------------------------------------------

def _b64(text):
    return base64.b64encode(text.encode()).decode().rstrip("=")


def offset_cursor(page, page_size):
    """The cursor the site's plain lists hand out after (page - 1) pages: base64 of the row offset
    ("MTA" = 10). None for the first page."""
    return _b64(str((page - 1) * page_size)) if page and page > 1 else None


def leaderboard_cursor(page, page_size):
    """The leaderboard's cursor for page N: base64 of "Post:<base64 launch offset>:<ad slots shown>".
    With 0 ad slots shown every page holds `page_size` (17) launches, so page N starts at
    (N - 1) * 17 (walked 2026-11-21: the same 56 launches in the same order as the site's own cursors).
    None for the first page."""
    return _b64(f"Post:{_b64(str((page - 1) * page_size))}:0") if page and page > 1 else None


# ---- resolvers -----------------------------------------------------------------------

def _path_parts(value, what):
    """A producthunt.com link -> its path segments; None when `value` is not a link. Raises for a
    link of another site."""
    if "://" not in value and not value.lower().startswith(("www.producthunt.com/", "producthunt.com/")):
        return None, {}
    parts = urlsplit(value if "://" in value else "https://" + value)
    if not _HOST_RE.match(parts.hostname or ""):
        raise ValueError(f"Not a producthunt.com link. Pass {what}.")
    return [segment for segment in parts.path.split("/") if segment], parse_qs(parts.query)


def _slug(value, what):
    slug = value.strip().lower()
    if not _SLUG_RE.match(slug):
        raise ValueError(f"Not a valid value. Pass {what}.")
    return slug


def resolve_product(value):
    """'notion' / '106091' / a product link (any tab of it, or one of its launches) -> the slug or id."""
    what = "a product slug (notion), a product id (106091) or a producthunt.com/products/… link"
    segments, _ = _path_parts(value, what)
    if segments is None:
        return _slug(value, what)
    if len(segments) >= 2 and segments[0] == "products":
        return _slug(segments[1], what)
    raise ValueError(f"That link is not a product page. Pass {what}.")


def resolve_launch(value):
    """'notion-custom-agents' / '1085132' / a launch link -> the slug or id."""
    what = ("a launch slug (notion-custom-agents), a launch id (1085132) or a "
            "producthunt.com/products/<product>/launches/<launch> link")
    segments, _ = _path_parts(value, what)
    if segments is None:
        return _slug(value, what)
    if len(segments) >= 4 and segments[0] == "products" and segments[2] == "launches":
        return _slug(segments[3], what)
    if len(segments) >= 2 and segments[0] == "posts":
        return _slug(segments[1], what)
    if len(segments) >= 3 and segments[0] == "r" and segments[1] == "p" and _ID_RE.match(segments[2]):
        return segments[2]
    raise ValueError(f"That link is not a launch page. Pass {what}.")


def resolve_user(value):
    """'rrhoover' / '@rrhoover' / a profile link -> the username."""
    what = "a username (rrhoover) or a producthunt.com/@username link"
    segments, _ = _path_parts(value, what)
    if segments is not None:
        if not segments or not segments[0].startswith("@"):
            raise ValueError(f"That link is not a profile page. Pass {what}.")
        value = segments[0]
    username = value.strip().lstrip("@")
    if not _USERNAME_RE.match(username):
        raise ValueError(f"Not a valid username. Pass {what}.")
    return username


def _listing(value, marker, what):
    segments, _ = _path_parts(value, what)
    if segments is None:
        return _slug(value, what)
    if len(segments) >= 2 and segments[0] == marker:
        return _slug(segments[1], what)
    raise ValueError(f"That link is not a /{marker}/ page. Pass {what}.")


def resolve_category(value):
    """'ai-agents' / a category link -> the slug."""
    return _listing(value, "categories", "a category slug (ai-agents) or a producthunt.com/categories/… link")


def resolve_topic(value):
    """'artificial-intelligence' / a topic link -> the slug."""
    return _listing(value, "topics", "a topic slug (artificial-intelligence) or a producthunt.com/topics/… link")


def resolve_comment(value):
    """'4824410' / a comment's link (…?comment=4824410) -> the comment id."""
    what = "a comment id (4824410) or a comment's link (…?comment=4824410)"
    segments, query = _path_parts(value, what)
    if segments is not None:
        value = (query.get("comment") or [""])[0]
        if not value:
            raise ValueError(f"That link names no comment. Pass {what}.")
    value = value.strip()
    if not _ID_RE.match(value):
        raise ValueError(f"Not a valid comment id. Pass {what}.")
    return value
