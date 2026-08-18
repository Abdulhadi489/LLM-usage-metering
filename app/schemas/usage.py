"""
Pydantic models define what a request body must look like (FastAPI rejects
anything that doesn't match, with a clean 422 — this is what the brief calls
"validation at the boundary") and what a response looks like.
"""
from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict


class TenantCreate(BaseModel):
    name: str


class TenantOut(BaseModel):
    # lets us build this straight from a SQLAlchemy row
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    plan_id: str
    created_at: datetime


class GenerateRequest(BaseModel):
    tenant_id: str
    usage_type: Literal["api_call", "ai_tokens"]

    # api_call uses this (defaults to 1 if omitted)
    quantity: Optional[int] = None

    # ai_tokens uses these four instead — quota is checked against their sum
    input_tokens: Optional[int] = None
    cached_input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None


class GenerateResponse(BaseModel):
    event_id: str
    tenant_id: str
    usage_type: str
    quantity: int
    duplicate: bool  # True if this call replayed an existing idempotency key


class UsageOut(BaseModel):
    tenant_id: str
    plan: str
    period_start: datetime
    period_end: datetime
    api_calls_used: int
    api_calls_limit: int
    ai_tokens_used: int
    ai_tokens_limit: int
    plan_monthly_price_cents: int   # flat fee, covers API call usage
    ai_token_cost_cents: int        # metered cost of AI tokens this month
    total_cost_cents: int           # plan_monthly_price_cents + ai_token_cost_cents
