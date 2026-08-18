"""
The heart of the capstone: record usage exactly once per idempotency key,
even under retries or a genuine race condition.
"""
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select

from app.db.models import UsageEvent, Tenant
from app.services.quota_service import check_quota


def _total_quantity(
    usage_type: str,
    quantity: int | None,
    input_tokens: int | None,
    cached_input_tokens: int | None,
    output_tokens: int | None,
    reasoning_tokens: int | None,
) -> int:
    if usage_type == "api_call":
        return quantity if quantity is not None else 1
    # ai_tokens: quota is checked against the sum of all four categories —
    # "token categories can't just be added together" (brief) refers to
    # pricing, not quota; for quota purposes a token is a token.
    return sum(x or 0 for x in [input_tokens, cached_input_tokens, output_tokens, reasoning_tokens])


def record_usage(
    db: Session,
    tenant: Tenant,
    idempotency_key: str,
    usage_type: str,
    quantity: int | None,
    input_tokens: int | None,
    cached_input_tokens: int | None,
    output_tokens: int | None,
    reasoning_tokens: int | None,
) -> tuple[UsageEvent, bool]:
    """
    Returns (event, was_duplicate).

    Raises quota_service.QuotaExceeded if this would push the tenant over
    their plan limit — the quota check happens BEFORE the insert, so usage
    that shouldn't have been allowed never gets recorded.
    """
    existing = db.scalar(
        select(UsageEvent).where(
            UsageEvent.tenant_id == tenant.id,
            UsageEvent.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing, True

    total_quantity = _total_quantity(
        usage_type, quantity, input_tokens, cached_input_tokens, output_tokens, reasoning_tokens
    )

    # raises QuotaExceeded if over limit
    check_quota(db, tenant, usage_type, total_quantity)

    event = UsageEvent(
        tenant_id=tenant.id,
        idempotency_key=idempotency_key,
        usage_type=usage_type,
        quantity=total_quantity,
        input_tokens=input_tokens,
        cached_input_tokens=cached_input_tokens,
        output_tokens=output_tokens,
        reasoning_tokens=reasoning_tokens,
    )
    db.add(event)
    try:
        db.commit()
    except IntegrityError:
        # We lost a race: another request with the same idempotency key
        # committed between our SELECT above and our INSERT here. The
        # UNIQUE constraint on (tenant_id, idempotency_key) is what actually
        # caught it — roll back our half-done insert and return the winner.
        db.rollback()
        existing = db.scalar(
            select(UsageEvent).where(
                UsageEvent.tenant_id == tenant.id,
                UsageEvent.idempotency_key == idempotency_key,
            )
        )
        return existing, True

    db.refresh(event)
    return event, False
