# 🚀 Product Hunt Scraper

Product Hunt Scraper is a **free and open-source** scraper that gets you **unlimited** detailed Product Hunt data for free.

## ✨ What Can I Get?

- 🚀 **Full profiles of 198K+ products** — website, socials, rating, followers, categories, awards, pros & cons, screenshots
- 🏆 **Every leaderboard since November 2013** — daily, weekly, monthly & yearly ranks with votes, comments and topics
- ⭐ **Full-text reviews, 1,600+ on Figma alone** — star ratings, pros, cons, the reviewer, views and votes
- 👥 **Makers, hunters & comments across 250 categories and 434 topics** — names, headlines, links, followers and every thread

## 📦 Example: A Full Product Hunt Product

```json
{
  "id": "106091",
  "slug": "notion",
  "name": "Notion",
  "link": "https://www.producthunt.com/products/notion",
  "tagline": "The all-in-one workspace",
  "description": "Notion is an all-in-one workspace that combines note-taking, project management, and task organization. It allows users to create customized databases…",
  "logo": "https://ph-files.imgix.net/ff3e2acf-884a-4f4c-a383-6edfe3de0d88.png",
  "website": "https://www.notion.so",
  "social": { "twitter": "https://x.com/notion", "linkedin": "https://www.linkedin.com/company/notionhq/", "instagram": "https://www.instagram.com/notionhq" },
  "mcp_servers": ["https://mcp.notion.com/mcp"],
  "rating": 4.83,
  "reviews_count": 1424,
  "founder_reviews_count": 905,
  "followers_count": 19046,
  "launches_count": 26,
  "awards_count": 54,
  "customers_count": 492,
  "is_top_product": true,
  "categories": [
    { "id": "35", "slug": "notes-documents", "name": "Note and writing apps", "link": "https://www.producthunt.com/categories/notes-documents" }
  ],
  "pros": [{ "name": "all-in-one workspace", "count": 198 }, { "name": "flexible customization", "count": 99 }],
  "cons": [{ "name": "steep learning curve", "count": 22 }, { "name": "slow performance", "count": 21 }],
  "latest_launch": { "id": "1279890", "name": "Notion: Context for your agents", "link": "https://www.producthunt.com/products/notion/launches/notion-context-for-your-agents" },
  "top_makers": [{ "name": "Simon Last", "link": "https://www.producthunt.com/@simon_last" }],
  "first_launched_at": "2015-09-14T00:53:06Z"
}
```

*Trimmed for readability.*

## 🚀 Unlimited Free Product Hunt Data — Get It in 60 Seconds

1️⃣ Clone and install:
```bash
git clone https://github.com/omkarcloud/product-hunt-scraper
cd product-hunt-scraper
python -m pip install -r requirements.txt
```

2️⃣ Start the API:
```bash
python run.py
```

Runs on your own connection. On a cloud server, add a residential proxy: set `PRODUCT_HUNT_PROXY=http://user:pass@host:port`.

3️⃣ Get your first data:
```bash
curl "http://localhost:8000/products/details?product=notion"
```

```json
{
  "id": "106091",
  "slug": "notion",
  "name": "Notion",
  "link": "https://www.producthunt.com/products/notion",
  "tagline": "The all-in-one workspace",
  "website": "https://www.notion.so",
  "website_domain": "notion.so",
  "social": { "twitter": "https://x.com/notion", "linkedin": "https://www.linkedin.com/company/notionhq/" },
  "app_links": { "ios": "https://www.producthunt.com/r/47e5478295cd4c", "android": "https://www.producthunt.com/r/3de4ff894c8110" },
  "rating": 4.83,
  "reviews_count": 1424,
  "followers_count": 19046,
  "launches_count": 26,
  "awards_count": 54,
  "alternatives_count": 50,
  "customers_count": 492,
  "is_top_product": true,
  "categories": [{ "slug": "notes-documents", "name": "Note and writing apps" }],
  "created_at": "2020-02-21T02:53:57Z"
}
```

All 23 endpoints are now live at `http://localhost:8000`.

## 📚 Endpoints

23 endpoints cover everything you need.

| Endpoint | Path | Returns |
|---|---|---|
| Product Details | `/products/details` | The whole product profile in one call (website contacts: hosted API only) |
| Search Products | `/products/search` | Products for any keyword, 10 per page |
| Product Reviews | `/products/reviews` | Full-text reviews with star ratings, pros, cons and the reviewer |
| Product Launches | `/products/launches` | Every launch with votes, comments and daily, weekly and monthly ranks |
| Product Alternatives | `/products/alternatives` | Competitors, the site's top picks and why to choose each |
| Makers / Awards | `/products/makers`, `/products/awards` | The team behind it and every badge it won |
| Product Customers | `/products/customers` | Products built with it, with their makers' notes |
| Daily / Weekly / Monthly / Yearly Leaderboard | `/leaderboards/daily`, `/leaderboards/weekly`, `/leaderboards/monthly`, `/leaderboards/yearly` | Every ranked launch of any day, week, month or year since 2013 |
| Launch Details | `/launches/details` | Votes, ranks, makers, hunter, media, tools (website contacts: hosted API only) |
| Search Launches | `/launches/search` | Launches for any keyword, with the topics of the matches |
| Launch Comments / Replies | `/launches/comments`, `/comments/replies` | Every comment thread and all of its replies |
| User Details | `/users/details` | A member's bio, links, badges, products and upvotes |
| Search Users | `/users/search` | Makers and hunters by name, with followers |
| User Launches | `/users/launches` | Every launch a member hunted |
| Categories / Category Products | `/categories/list`, `/categories/products` | All 250 categories and their products, with 7 sorts and tag filters |
| Topics / Topic Products | `/topics/list`, `/topics/products` | All 434 topics and their products, with 8 sorts |


## 🔍 Exploring Parameters

The same API is hosted on Omkar Cloud, and its playground is the easiest place to try parameters and see raw responses. Once a request looks right, run it locally for **unlimited free** data.

1. [Try the endpoints in the playground](https://www.omkar.cloud/tools/product-hunt-scraper/playground?utm_source=github&utm_medium=readme&utm_campaign=product-hunt-scraper&utm_content=exploring-parameters). Every parameter is pre-filled, so you see real data in one click. No sign-up needed.
2. [Sign up free](https://www.omkar.cloud/auth/sign-up?redirect=/tools/product-hunt-scraper/playground&utm_source=github&utm_medium=readme&utm_campaign=product-hunt-scraper&utm_content=exploring-parameters-sign-up) for 1,000 calls every month, no credit card.
3. Open the **Code** tab, copy the code, replace `https://product-hunt-scraper.omkar.cloud` with `http://localhost:8000` and drop the `API-Key` header. It now runs against your local API.

```python
import requests

# copied from the playground, host swapped for the local API
response = requests.get(
    "http://localhost:8000/products/details",
    params={"product": "notion"},
)
print(response.json())
```

## 💬 Have Questions? We Have Answers.

You're a developer — we know how hard completing a project can be. So we offer full support: just message us and we'll reply ✅ with a solution within 1 working day.

[![Message Us on WhatsApp about Product Hunt Scraper](https://raw.githubusercontent.com/omkarcloud/assets/master/images/whatsapp-us.png)](https://www.omkar.cloud/l/product-hunt-scraper-github-whatsapp)

[![Ask Us by Email about Product Hunt Scraper](https://raw.githubusercontent.com/omkarcloud/assets/master/images/ask-on-email.png)](mailto:happy.to.help@omkar.cloud?subject=Help%20with%20Product%20Hunt%20Scraper%20API&body=I%20need%20help%20using%20the%20Product%20Hunt%20Scraper%20API.)

## ⚡ Popular Scrapers by Omkar Cloud

- [**Google Maps Scraper (3,100+ GitHub Stars)**](https://github.com/omkarcloud/google-maps-scraper) — type "dentists in New York", get every business as a ready-to-call lead list: phones, emails, websites & reviews. Up to 100K free leads/month.
- [**G2 Scraper**](https://www.omkar.cloud/tools/g2-scraper) — G2 product details, ratings & AI-found contacts
- [**Website Email Contact Scraper**](https://www.omkar.cloud/tools/website-email-contact-scraper) — emails, phones & socials from any website
- [**AliExpress Scraper**](https://www.omkar.cloud/tools/aliexpress-scraper-api) — live product details, SKU variants, stock & shipping
- [**Booking Scraper**](https://www.omkar.cloud/tools/booking-scraper) — Booking.com hotels: prices, ratings, rooms & amenities
- [**Etsy Scraper**](https://www.omkar.cloud/tools/etsy-scraper) — Etsy products: prices, discounts, shops & variations

## ⭐ Love It? [Star It ⭐!](https://github.com/omkarcloud/product-hunt-scraper)

Star the repo ⭐ and become my star hero!

It's just 1 click, but it means the world to me.

[![Star us on GitHub](https://raw.githubusercontent.com/omkarcloud/google-maps-scraper/master/screenshots/star-us.png)](https://github.com/omkarcloud/product-hunt-scraper)
