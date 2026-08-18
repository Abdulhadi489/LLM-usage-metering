def test_just_under_limit_is_allowed(client, tenant):
    body = {"tenant_id": tenant["id"],
            "usage_type": "api_call", "quantity": 999}
    resp = client.post("/generate", json=body,
                       headers={"Idempotency-Key": "bulk-999"})
    assert resp.status_code == 200

    usage = client.get(f"/usage/{tenant['id']}").json()
    assert usage["api_calls_used"] == 999


def test_exactly_at_limit_is_allowed(client, tenant):
    """Free plan limit is 1,000 — call #1,000 must succeed, not fail."""
    body = {"tenant_id": tenant["id"],
            "usage_type": "api_call", "quantity": 1000}
    resp = client.post("/generate", json=body,
                       headers={"Idempotency-Key": "bulk-1000"})
    assert resp.status_code == 200

    usage = client.get(f"/usage/{tenant['id']}").json()
    assert usage["api_calls_used"] == 1000


def test_one_over_limit_is_rejected_with_402_on_free_plan(client, tenant):
    """Call #1,001 must fail — and Free plan's rejection is 402 (there's a real fix: upgrade)."""
    client.post(
        "/generate",
        json={"tenant_id": tenant["id"],
              "usage_type": "api_call", "quantity": 1000},
        headers={"Idempotency-Key": "bulk-1000"},
    )
    over = client.post(
        "/generate",
        json={"tenant_id": tenant["id"],
              "usage_type": "api_call", "quantity": 1},
        headers={"Idempotency-Key": "one-more"},
    )
    assert over.status_code == 402
    assert "upgrade" in over.json()["detail"].lower()

    # And the rejected call must NOT have been recorded
    usage = client.get(f"/usage/{tenant['id']}").json()
    assert usage["api_calls_used"] == 1000


def test_pro_plan_over_limit_returns_429(client, tenant, set_plan):
    """Pro plan's rejection is 429 — no in-app fix this month, unlike Free's 402."""
    set_plan(tenant["id"], "pro")

    client.post(
        "/generate",
        json={"tenant_id": tenant["id"],
              "usage_type": "api_call", "quantity": 50_000},
        headers={"Idempotency-Key": "pro-bulk"},
    )
    over = client.post(
        "/generate",
        json={"tenant_id": tenant["id"],
              "usage_type": "api_call", "quantity": 1},
        headers={"Idempotency-Key": "pro-over"},
    )
    assert over.status_code == 429


def test_ai_tokens_quota_sums_all_four_categories(client, tenant):
    """40k + 30k + 20k + 10k = exactly the 100k Free-plan token limit."""
    body = {
        "tenant_id": tenant["id"],
        "usage_type": "ai_tokens",
        "input_tokens": 40_000,
        "cached_input_tokens": 30_000,
        "output_tokens": 20_000,
        "reasoning_tokens": 10_000,
    }
    at_limit = client.post("/generate", json=body,
                           headers={"Idempotency-Key": "tok-1"})
    assert at_limit.status_code == 200

    usage = client.get(f"/usage/{tenant['id']}").json()
    assert usage["ai_tokens_used"] == 100_000

    over = client.post(
        "/generate",
        json={"tenant_id": tenant["id"],
              "usage_type": "ai_tokens", "output_tokens": 1},
        headers={"Idempotency-Key": "tok-2"},
    )
    assert over.status_code == 402


def test_unknown_tenant_returns_404(client):
    resp = client.get("/usage/does-not-exist")
    assert resp.status_code == 404
