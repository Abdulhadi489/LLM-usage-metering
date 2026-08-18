"""
Stripe Checkout session creation + webhook handling.

Payment truth lives at Stripe; this file's job is to mirror it into our
`subscriptions` table through VERIFIED, DEDUPLICATED webhook events only —
never by trusting anything the client claims about its own plan.
"""
import stripe
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.core.config import (
    STRIPE_SECRET_KEY,
    STRIPE_WEBHOOK_SECRET,
    STRIPE_PRICE_ID_PRO,
    APP_BASE_URL,
)
from app.db.models import Tenant, Subscription, ProcessedWebhookEvent

stripe.api_key = STRIPE_SECRET_KEY


class WebhookError(Exception):
    """Raised for a bad/forged webhook or one referencing an unknown tenant — the router turns this into a 400."""
    pass


def create_checkout_session(tenant: Tenant) -> str:
    """
    Creates a Stripe test-mode Checkout session for this tenant to upgrade to
    Pro. `client_reference_id` is how we find the tenant again when the
    checkout.session.completed webhook arrives — Stripe echoes it back on
    the event.
    """
    session = stripe.checkout.Session.create(
        mode="subscription",
        line_items=[{"price": STRIPE_PRICE_ID_PRO, "quantity": 1}],
        client_reference_id=tenant.id,
        success_url=f"{APP_BASE_URL}/billing/success?tenant_id={tenant.id}",
        cancel_url=f"{APP_BASE_URL}/billing/cancel?tenant_id={tenant.id}",
    )
    return session.url


def _get_or_create_subscription(db: Session, tenant_id: str) -> Subscription:
    sub = db.scalar(select(Subscription).where(
        Subscription.tenant_id == tenant_id))
    if not sub:
        sub = Subscription(tenant_id=tenant_id, status="none")
        db.add(sub)
    return sub


def _find_tenant_by_stripe_customer(db: Session, stripe_customer_id: str) -> Tenant | None:
    sub = db.scalar(
        select(Subscription).where(
            Subscription.stripe_customer_id == stripe_customer_id)
    )
    return db.get(Tenant, sub.tenant_id) if sub else None


def _apply_checkout_completed(db: Session, obj: dict) -> None:
    tenant_id = obj.get("client_reference_id")
    tenant = db.get(Tenant, tenant_id) if tenant_id else None
    if not tenant:
        raise WebhookError(
            f"checkout.session.completed with unknown tenant: {tenant_id}")

    sub = _get_or_create_subscription(db, tenant.id)
    sub.stripe_customer_id = obj.get("customer")
    sub.stripe_subscription_id = obj.get("subscription")
    sub.status = "active"
    tenant.plan_id = "pro"


def _apply_subscription_updated(db: Session, obj: dict) -> None:
    tenant = _find_tenant_by_stripe_customer(db, obj.get("customer"))
    if not tenant:
        raise WebhookError(
            f"subscription.updated for unknown customer: {obj.get('customer')}")

    sub = _get_or_create_subscription(db, tenant.id)
    status = obj.get("status", "active")
    sub.status = status
    sub.stripe_subscription_id = obj.get("id")
    # Two-state sync: only an "active" Stripe subscription keeps a tenant on
    # Pro. Anything else (past_due, canceled, unpaid...) drops them to Free.
    tenant.plan_id = "pro" if status == "active" else "free"


def _apply_subscription_deleted(db: Session, obj: dict) -> None:
    tenant = _find_tenant_by_stripe_customer(db, obj.get("customer"))
    if not tenant:
        raise WebhookError(
            f"subscription.deleted for unknown customer: {obj.get('customer')}")

    sub = _get_or_create_subscription(db, tenant.id)
    sub.status = "canceled"
    tenant.plan_id = "free"


_HANDLERS = {
    "checkout.session.completed": _apply_checkout_completed,
    "customer.subscription.updated": _apply_subscription_updated,
    "customer.subscription.deleted": _apply_subscription_deleted,
}


def handle_webhook_event(db: Session, payload: bytes, sig_header: str) -> dict:
    """
    1. Verify the signature — a forged/bad signature raises WebhookError,
       the router turns that into a 400, nothing in the DB changes.
    2. Dedupe — an event id we've already processed is ignored, not
       reapplied (Stripe redelivers events; this is expected, not a bug).
    3. Dispatch to the matching handler, which updates subscriptions/tenant.
    """
    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, STRIPE_WEBHOOK_SECRET)
    except (ValueError, stripe.error.SignatureVerificationError) as e:
        raise WebhookError(f"invalid webhook signature: {e}")

    if db.get(ProcessedWebhookEvent, event["id"]):
        return {"status": "ignored_duplicate", "event_id": event["id"]}

    handler = _HANDLERS.get(event["type"])
    if handler:
        handler(db, event["data"]["object"])

    db.add(ProcessedWebhookEvent(
        stripe_event_id=event["id"], event_type=event["type"]))
    db.commit()

    return {"status": "processed", "event_id": event["id"], "type": event["type"]}
