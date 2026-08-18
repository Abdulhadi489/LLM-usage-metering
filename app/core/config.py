"""
Settings + pinned plan config, loaded once at import time.

Why plans live here and not in the database: there are only two of them, they
don't vary per tenant, and the brief explicitly wants pricing/quota constants
"pinned in config and covered by tests" — a Python dict is the most honest
representation of that.

NOTE — Pro's exact limits and price aren't specified in the brief (it just
says "Higher limits"). The numbers below are a documented assumption, easy to
change in this one place if you want different numbers.
"""
import os
from dotenv import load_dotenv

load_dotenv()

APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:8000")
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
STRIPE_PRICE_ID_PRO = os.getenv("STRIPE_PRICE_ID_PRO", "")

PLANS = {
    "free": {
        "name": "Free",
        "api_call_limit": 1_000,
        "ai_token_limit": 100_000,
        "monthly_price_cents": 0,
    },
    "pro": {
        "name": "Pro",
        "api_call_limit": 50_000,
        "ai_token_limit": 5_000_000,
        "monthly_price_cents": 4_900,  # $49.00/month — documented assumption
    },
}

# Cents per 1,000,000 tokens. Not specified exactly in the brief (it gives
# the qualitative rules, not numbers) — these are a documented assumption,
# roughly shaped like real-world LLM API pricing. Change here if you want
# different numbers; nothing else in the app needs to change.
#
# Rules encoded by cost_service.py using these constants:
#   - cached_input is cheaper than input
#   - reasoning_tokens are billed at the OUTPUT rate ("reasoning tokens
#     count as output tokens" — brief), not a separate rate
#   - categories are NOT just summed then priced once — each gets its own rate
TOKEN_PRICING_CENTS_PER_MILLION = {
    "input": 300,        # $3.00 / 1M input tokens
    # $0.75 / 1M cached input tokens (75% cheaper than input)
    "cached_input": 75,
    "output": 1_500,     # $15.00 / 1M output tokens — reasoning tokens use this rate too
}
