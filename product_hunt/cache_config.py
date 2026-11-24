"""Cache TTL per /product-hunt/* endpoint (cache.py, keyed on the validated
params). Votes, comments and reviews move by the minute on launch day and
hardly at all a week later; the TTLs follow the first case.
"""
from datetime import timedelta

# Search results reorder as products gather reviews and followers: slowly.
SEARCH_CACHE = timedelta(hours=1)
# A product's followers, rating and latest launch change a few times a day at most.
PRODUCT_CACHE = timedelta(hours=1)
# New reviews arrive a few times a day on a busy product.
REVIEWS_CACHE = timedelta(hours=1)
# A product's launches, team, awards, alternatives and customers: new rows are rare.
PRODUCT_LIST_CACHE = timedelta(hours=6)
# A launch's votes and comment count climb all through launch day.
LAUNCH_CACHE = timedelta(minutes=15)
# Comment threads and their replies grow through launch day.
COMMENTS_CACHE = timedelta(minutes=15)
# A leaderboard reorders through the day (and is shuffled for the day's first 4 hours).
LEADERBOARD_CACHE = timedelta(minutes=10)
# The category tree and the topic list change when the site adds one.
DIRECTORY_CACHE = timedelta(hours=24)
# A category's or topic's products: new launches join daily, the ranking drifts.
LISTING_CACHE = timedelta(hours=1)
# A profile's counts and recent activity.
USER_CACHE = timedelta(hours=1)
