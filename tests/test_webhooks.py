"""
Signature verification is pure HMAC-SHA256 math (Stripe's own algorithm),
so we can sign fake events ourselves with the test webhook secret and prove
verification works — no real Stripe account or network call needed.
"""
import hmac
import hashlib
import json
import time

from app.core.config import STRIPE_WEBHOOK_SECRET


def _sign(payload: bytes, secret: str) -> str:
    """Reproduces Stripe's own signing scheme: t=<timestamp>,v1=<hmac-sha256 hex>."""
    timestamp = str(int(time.time()))
    signed_payload = f"{timestamp}.{payload.decode()}"
    signature = hmac.new(
        secret.encode(), signed_payload.encode(), hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={signature}"


def _make_event(event_id: str, event_type: str, data_object: dict) -> bytes:
    return json.dumps(
        {"id": event_id, "type": event_type, "data": {"object": data_object}}
    ).encode()


def _post_webhook(client, payload: bytes, secret: str = STRIPE_WEBHOOK_SECRET):
    return client.post(
        "/webhooks/stripe",
        content=payload,
        headers={
            "stripe-signature": _sign(payload, secret), "Content-Type": "application/json"},
    )


def test_checkout_completed_flips_tenant_free_to_pro(client, tenant):
    payload = _make_event(
        "evt_checkout_1",
        "checkout.session.completed",
        {"client_reference_id": tenant["id"],
            "customer": "cus_1", "subscription": "sub_1"},
    )
    resp = _post_webhook(client, payload)

    assert resp.status_code == 200
    assert resp.json()["status"] == "processed"

    usage = client.get(f"/usage/{tenant['id']}").json()
    assert usage["plan"] == "pro"
    assert usage["api_calls_limit"] == 50_000  # Pro limit, not Free's 1,000


def test_forged_signature_is_rejected_and_nothing_changes(client, tenant):
    payload = _make_event(
        "evt_forged",
        "checkout.session.completed",
        {"client_reference_id": tenant["id"],
            "customer": "cus_x", "subscription": "sub_x"},
    )
    resp = _post_webhook(client, payload, secret="whsec_totally_wrong_secret")

    assert resp.status_code == 400

    usage = client.get(f"/usage/{tenant['id']}").json()
    assert usage["plan"] == "free"  # forged event must not have applied


def test_same_event_replayed_is_processed_only_once(client, tenant):
    payload = _make_event(
        "evt_dup",
        "checkout.session.completed",
        {"client_reference_id": tenant["id"],
            "customer": "cus_dup", "subscription": "sub_dup"},
    )
    first = _post_webhook(client, payload)
    # Stripe redelivering the same event
    second = _post_webhook(client, payload)

    assert first.json()["status"] == "processed"
    assert second.json()["status"] == "ignored_duplicate"


def test_subscription_deleted_downgrades_tenant_to_free(client, tenant):
    # Upgrade first
    _post_webhook(
        client,
        _make_event(
            "evt_checkout_2",
            "checkout.session.completed",
            {"client_reference_id": tenant["id"],
                "customer": "cus_2", "subscription": "sub_2"},
        ),
    )
    assert client.get(f"/usage/{tenant['id']}").json()["plan"] == "pro"

    # Then cancel
    resp = _post_webhook(
        client,
        _make_event("evt_deleted_2", "customer.subscription.deleted", {
                    "id": "sub_2", "customer": "cus_2"}),
    )

    assert resp.status_code == 200
    assert client.get(f"/usage/{tenant['id']}").json()["plan"] == "free"


def test_subscription_updated_past_due_downgrades_to_free(client, tenant):
    _post_webhook(
        client,
        _make_event(
            "evt_checkout_3",
            "checkout.session.completed",
            {"client_reference_id": tenant["id"],
                "customer": "cus_3", "subscription": "sub_3"},
        ),
    )
    assert client.get(f"/usage/{tenant['id']}").json()["plan"] == "pro"

    resp = _post_webhook(
        client,
        _make_event(
            "evt_updated_3",
            "customer.subscription.updated",
            {"id": "sub_3", "customer": "cus_3", "status": "past_due"},
        ),
    )

    assert resp.status_code == 200
    assert client.get(f"/usage/{tenant['id']}").json()["plan"] == "free"
