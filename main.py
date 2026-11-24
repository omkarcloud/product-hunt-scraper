"""Use the scraper straight from Python, no server needed.

    python main.py

Each call validates its params with the same schema the API uses (so the
defaults apply) and returns the same JSON the API does, except that a list
keeps its `pagination` block instead of next / previous links. The results
are written to output/*.json.
"""
import json
import os

from product_hunt import api, schemas
from schema_fields import load_query

os.makedirs("output", exist_ok=True)


def run(schema_cls, impl, **params):
    data, error = load_query(schema_cls, {k: str(v) for k, v in params.items()})
    if error:
        raise ValueError(error)
    return impl(**data)


def save(name, data):
    path = os.path.join("output", name)
    with open(path, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"saved {path}")


if __name__ == "__main__":
    # Notion's full profile: website, socials, rating, followers, categories, awards, pros and cons
    save("products_details.json", run(schemas.ProductSchema, api.product_details, product='notion'))

    # the products that match "notion", 10 per page, the best match first
    save("products_search.json", run(schemas.ProductSearchSchema, api.products_search, query='notion'))

    # Notion's reviews with their full text, star ratings, pros, cons and reviewer, 10 per page
    save("products_reviews.json", run(schemas.ProductReviewsSchema, api.product_reviews, product='notion'))
