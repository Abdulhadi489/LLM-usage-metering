from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.usage import GenerateRequest, GenerateResponse, UsageOut
from app.services.meter_service import record_usage
from app.services.quota_service import QuotaExceeded, usage_this_month, month_bounds
from app.services.cost_service import (
    compute_monthly_cost_cents,
    ai_token_events_this_month,
    token_cost_cents,
)
from app.core.config import PLANS
from app.routers.deps import get_tenant_or_404

router = APIRouter()


@router.post("/generate", response_model=GenerateResponse)
def generate(
    body: GenerateRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    db: Session = Depends(get_db),
):
    """
    The one dummy billable endpoint. Records usage, enforces quota.
    Requires an `Idempotency-Key` header — same key + same tenant = same
    result returned, never a second usage event.
    """
    tenant = get_tenant_or_404(db, body.tenant_id)

    try:
        event, was_duplicate = record_usage(
            db=db,
            tenant=tenant,
            idempotency_key=idempotency_key,
            usage_type=body.usage_type,
            quantity=body.quantity,
            input_tokens=body.input_tokens,
            cached_input_tokens=body.cached_input_tokens,
            output_tokens=body.output_tokens,
            reasoning_tokens=body.reasoning_tokens,
        )
    except QuotaExceeded as e:
        raise HTTPException(status_code=e.status_code, detail=e.reason)

    return GenerateResponse(
        event_id=event.id,
        tenant_id=event.tenant_id,
        usage_type=event.usage_type,
        quantity=event.quantity,
        duplicate=was_duplicate,
    )


@router.get("/usage/{tenant_id}", response_model=UsageOut)
def get_usage(tenant_id: str, db: Session = Depends(get_db)):
    """Rollup: usage vs limit, and cost, for the current calendar month."""
    tenant = get_tenant_or_404(db, tenant_id)
    plan = PLANS[tenant.plan_id]
    start, end = month_bounds()

    ai_token_cost_cents = sum(
        token_cost_cents(
            input_tokens=e.input_tokens or 0,
            cached_input_tokens=e.cached_input_tokens or 0,
            output_tokens=e.output_tokens or 0,
            reasoning_tokens=e.reasoning_tokens or 0,
        )
        for e in ai_token_events_this_month(db, tenant.id)
    )
    total_cost_cents = compute_monthly_cost_cents(db, tenant)

    return UsageOut(
        tenant_id=tenant.id,
        plan=tenant.plan_id,
        period_start=start,
        period_end=end,
        api_calls_used=usage_this_month(db, tenant.id, "api_call"),
        api_calls_limit=plan["api_call_limit"],
        ai_tokens_used=usage_this_month(db, tenant.id, "ai_tokens"),
        ai_tokens_limit=plan["ai_token_limit"],
        plan_monthly_price_cents=plan["monthly_price_cents"],
        ai_token_cost_cents=ai_token_cost_cents,
        total_cost_cents=total_cost_cents,
    )
