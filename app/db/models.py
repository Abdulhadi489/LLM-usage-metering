"""
The four tables from DESIGN.md. SQLite doesn't have a native UUID type, so
IDs are stored as 36-char strings (standard UUID4 text form) — this also
means the exact same models work unchanged on Postgres later.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Integer, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    plan_id: Mapped[str] = mapped_column(
        String(20), nullable=False, default="free")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow)


class Subscription(Base):
    """Mirrors Stripe's view of a tenant's paid plan. Wired up in Phase 3."""

    __tablename__ = "subscriptions"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id"), unique=True, nullable=False
    )
    stripe_customer_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="none")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class UsageEvent(Base):
    """
    The append-only usage ledger. Never updated, never deleted.

    The UniqueConstraint below is the actual idempotency guarantee — the
    database itself refuses a second row with the same (tenant_id,
    idempotency_key), which holds even if two identical requests arrive at
    the exact same instant (a race the application code alone can't fully
    prevent).
    """

    __tablename__ = "usage_events"
    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key",
                         name="uq_tenant_idempotency_key"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    usage_type: Mapped[str] = mapped_column(
        String(20), nullable=False)  # "api_call" | "ai_tokens"

    # For api_call: number of calls. For ai_tokens: sum of the 4 categories
    # below. This is the number quota checks compare against the plan limit.
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    # Only populated when usage_type == "ai_tokens" — needed for Phase 4 cost math.
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached_input_tokens: Mapped[int | None] = mapped_column(
        Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reasoning_tokens: Mapped[int | None] = mapped_column(
        Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )


class ProcessedWebhookEvent(Base):
    """Dedupe table for Stripe webhooks. Wired up in Phase 3."""

    __tablename__ = "processed_webhook_events"

    stripe_event_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow)
