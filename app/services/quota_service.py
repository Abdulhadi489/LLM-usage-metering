"""
All quota math lives here — pure business logic, no HTTP, no FastAPI.

Design decisions (explainable at demo):
1. Quota period = current UTC calendar month, based on usage_events.created_at.
   Documented simplification from DESIGN.md — same rule for Free and Pro.
2. The limit is INCLUSIVE: a tenant may use up to and including their limit.
   The request that would push usage past the limit is the one rejected.
   (Free plan, limit 1,000: call #1,000 succeeds, call #1,001 is rejected.)
3. Free plan exceeded -> 402 Payment Required (there's a real fix: upgrade).
   Pro plan exceeded   -> 429 Too Many Requests (no in-app fix this month;
   overage billing is an explicit stretch goal, not core scope).
"""
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import UsageEvent, Tenant
from app.core.config import PLANS


def month_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    """Returns (start, end) of the current UTC calendar month."""
    now = now or datetime.now(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = (
        start.replace(year=start.year + 1, month=1)
        if start.month == 12
        else start.replace(month=start.month + 1)
    )
    return start, end


def usage_this_month(db: Session, tenant_id: str, usage_type: str) -> int:
    """Sum of `quantity` for this tenant/usage_type within the current month."""
    start, end = month_bounds()
    total = db.scalar(
        select(func.coalesce(func.sum(UsageEvent.quantity), 0)).where(
            UsageEvent.tenant_id == tenant_id,
            UsageEvent.usage_type == usage_type,
            UsageEvent.created_at >= start,
            UsageEvent.created_at < end,
        )
    )
    return total or 0


class QuotaExceeded(Exception):
    """Raised when recording `requested_quantity` more would exceed the plan limit."""

    def __init__(self, reason: str, status_code: int):
        self.reason = reason
        self.status_code = status_code
        super().__init__(reason)


def check_quota(db: Session, tenant: Tenant, usage_type: str, requested_quantity: int) -> None:
    plan = PLANS[tenant.plan_id]
    limit_key = "api_call_limit" if usage_type == "api_call" else "ai_token_limit"
    limit = plan[limit_key]

    current = usage_this_month(db, tenant.id, usage_type)

    if current + requested_quantity > limit:
        if tenant.plan_id == "free":
            raise QuotaExceeded(
                reason=(
                    f"Free plan limit of {limit} {usage_type} reached "
                    f"({current}/{limit} used this month). Upgrade to Pro for higher limits."
                ),
                status_code=402,
            )
        raise QuotaExceeded(
            reason=(
                f"Pro plan limit of {limit} {usage_type} reached "
                f"({current}/{limit} used this month)."
            ),
            status_code=429,
        )
