"""The site's own GraphQL operations, as its pages send them.

operations.json holds, per operation the scraper uses: the query text, its
sha256 and the variables the site's page sends with it (the ones that name
a record are blank, the caller fills them). The text is the document the
site's scripts carry, printed the way its Apollo client prints it before
hashing: `__typename` added to every selection set, no ignored characters.
Each sha256 equals the hash the browser sent for that operation (compared
for 23 operations, 2026-11-21).

How the site's client sends a query, and so how fetch.py does:
  1. GET  /frontend/graphql?operationName=…&variables=…&extensions=…   the
     hash only (extensions.persistedQuery.sha256Hash), no text;
  2. when the answer is {"errors":[{"message":"PersistedQueryNotFound"}]},
     POST the same with the text added. The server runs a text only when
     the hash beside it is the sha256 of that text; text alone answers
     "This request could not be processed".
"""
import hashlib
import json
import os
from urllib.parse import quote

GRAPHQL_PATH = "/frontend/graphql"
CLIENT_LIBRARY = {"name": "@apollo/client", "version": "4.3.6"}
NOT_REGISTERED = "PersistedQueryNotFound"

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "operations.json"), encoding="utf-8") as _file:
    OPERATIONS = json.load(_file)

# What encodeURIComponent leaves as it is, so the link reads as the browser's does.
_URI_SAFE = "-_.!~*'()"


def _compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def sha256_of(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def variables(name, changed=None):
    """The variables the page sends with operation `name`, with `changed` laid over them."""
    return {**OPERATIONS[name]["variables"], **(changed or {})}


def extensions(name):
    return {"clientLibrary": CLIENT_LIBRARY, "persistedQuery": {"version": 1, "sha256Hash": OPERATIONS[name]["sha256"]}}


def get_query(name, sent):
    """The query string of the hash-only GET, in the browser's own order of keys."""
    pairs = (("operationName", name), ("variables", _compact(sent)), ("extensions", _compact(extensions(name))))
    return "&".join(f"{key}={quote(value, safe=_URI_SAFE)}" for key, value in pairs)


def post_body(name, sent):
    """The body of the POST that carries the text with its hash."""
    return _compact({"operationName": name, "variables": sent, "extensions": extensions(name),
                     "query": OPERATIONS[name]["text"]})
