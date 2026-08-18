"""
Checkout SESSION CREATION is a real Stripe network call, which we can't (and
shouldn't) make in an automated test. We monkeypatch stripe.checkout.Session.create
to prove our endpoint sends the correct data, without touching the network.
"""
from app.services import billing_service


def test_checkout_sends_correct_tenant_reference_and_mode(client, tenant, monkeypatch):
    captured = {}

    class FakeSession:
        url = "https://checkout.stripe.com/fake-session-url"

    def fake_create(**kwargs):
        captured.update(kwargs)
        return FakeSession()

    monkeypatch.setattr(
        billing_service.stripe.checkout.Session, "create", fake_create)

    resp = client.post("/billing/checkout", json={"tenant_id": tenant["id"]})

    assert resp.status_code == 200
    assert resp.json()[
        "checkout_url"] == "https://checkout.stripe.com/fake-session-url"
    assert captured["client_reference_id"] == tenant["id"]
    assert captured["mode"] == "subscription"


def test_checkout_for_unknown_tenant_returns_404(client):
    resp = client.post("/billing/checkout",
                       json={"tenant_id": "does-not-exist"})
    assert resp.status_code == 404
