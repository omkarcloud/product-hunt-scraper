"""Configuration for the Product Hunt Scraper. Everything can be set with an environment
variable; the defaults work out of the box.

    PORT                 port the API listens on (default 8000)
    PRODUCT_HUNT_PROXY   proxy URL for every request, e.g. http://user:pass@host:port
                         (default: none, requests go out from your own connection)
                         Runs on your own connection. On a cloud server, add a
                         residential proxy: Product Hunt's Cloudflare refuses many
                         server addresses.

Everything else below is a plain constant with a working default.
"""
import os

PORT = int(os.environ.get("PORT", "8000"))

PRODUCT_HUNT_PROXY = os.environ.get("PRODUCT_HUNT_PROXY") or None


# ---- what the code reads off config: defaults for a direct run ----
MAX_RETRIES = 3
PRODUCT_HUNT_BLOCK_HOLD_S = 600
PRODUCT_HUNT_EXIT = PRODUCT_HUNT_PROXY      # the exit every session leaves through: your proxy, or direct
PRODUCT_HUNT_FALLBACK_EXIT = None
PRODUCT_HUNT_SHOW_PROFILE_DATA_ONLY = False
RETRY_BACKOFF = 2
