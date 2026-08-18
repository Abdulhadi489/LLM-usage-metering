"""
Converts usage into cost_cents. See config.py for the pinned pricing
constants and the reasoning behind them.

Cost rules (all pinned, all covered by tests below in test_cost.py):
  - API calls: no per-call charge. The plan's flat monthly_price_cents IS
    the cost for API call usage (Free=$0, Pro=$49/mo). Overage billing is
    an explicit stretch goal, out of core scope.
  - AI tokens: priced per category, NOT as one flat rate on the sum:
      * input_tokens          -> input rate
      * cached_input_tokens   -> cached rate (cheaper than input)
      * output_tokens         -> output rate
      * reasoning_tokens      -> ALSO billed at the output rate (brief:
                                  "reasoning tokens count as output tokens")
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import PLANS, TOKEN_PRICING_CENTS_PER_MILLION
from app.db.models import UsageEvent, Tenant
from app.services.quota_service import month_bounds


def token_cost_cents(
    input_tokens: int = 0,
    cached_input_tokens: int = 0,
    output_tokens: int = 0,
    reasoning_tokens: int = 0,
) -> int:
    """Cost of one ai_tokens usage event, in whole cents (rounded)."""
    pricing = TOKEN_PRICING_CENTS_PER_MILLION

    # Reasoning tokens are billed at the output rate, not summed in with
    # output first and not given a rate of their own — so we fold them into
    # one "output-priced" bucket here, on purpose, before pricing.
    output_priced_tokens = output_tokens + reasoning_tokens

    raw_cents = (
        input_tokens * pricing["input"]
        + cached_input_tokens * pricing["cached_input"]
        + output_priced_tokens * pricing["output"]
    ) / 1_000_000

    return round(raw_cents)


def ai_token_events_this_month(db: Session, tenant_id: str) -> list[UsageEvent]:
    start, end = month_bounds()
    return list(
        db.scalars(
            select(UsageEvent).where(
                UsageEvent.tenant_id == tenant_id,
                UsageEvent.usage_type == "ai_tokens",
                UsageEvent.created_at >= start,
                UsageEvent.created_at < end,
            )
        )
    )


def compute_monthly_cost_cents(db: Session, tenant: Tenant) -> int:
    """Plan's flat price (covers API calls) + metered cost of every ai_tokens event this month."""
    total = PLANS[tenant.plan_id]["monthly_price_cents"]

    for event in ai_token_events_this_month(db, tenant.id):
        total += token_cost_cents(
            input_tokens=event.input_tokens or 0,
            cached_input_tokens=event.cached_input_tokens or 0,
            output_tokens=event.output_tokens or 0,
            reasoning_tokens=event.reasoning_tokens or 0,
        )

    return total
