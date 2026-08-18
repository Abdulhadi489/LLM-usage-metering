def test_same_idempotency_key_records_exactly_once(client, tenant):
    """The core guarantee: retrying the same request never double-counts."""
    headers = {"Idempotency-Key": "req-001"}
    body = {"tenant_id": tenant["id"], "usage_type": "api_call", "quantity": 1}

    first = client.post("/generate", json=body, headers=headers)
    second = client.post("/generate", json=body,
                         headers=headers)  # simulated retry

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["event_id"] == second.json()[
        "event_id"]  # same row, not a new one
    assert first.json()["duplicate"] is False
    assert second.json()["duplicate"] is True

    usage = client.get(f"/usage/{tenant['id']}").json()
    assert usage["api_calls_used"] == 1  # NOT 2


def test_retrying_five_times_still_counts_once(client, tenant):
    headers = {"Idempotency-Key": "req-retry-storm"}
    body = {"tenant_id": tenant["id"], "usage_type": "api_call", "quantity": 1}

    for _ in range(5):
        resp = client.post("/generate", json=body, headers=headers)
        assert resp.status_code == 200

    usage = client.get(f"/usage/{tenant['id']}").json()
    assert usage["api_calls_used"] == 1


def test_different_idempotency_keys_record_separately(client, tenant):
    body = {"tenant_id": tenant["id"], "usage_type": "api_call", "quantity": 1}
    client.post("/generate", json=body, headers={"Idempotency-Key": "req-a"})
    client.post("/generate", json=body, headers={"Idempotency-Key": "req-b"})

    usage = client.get(f"/usage/{tenant['id']}").json()
    # these are genuinely 2 different actions
    assert usage["api_calls_used"] == 2


def test_missing_idempotency_key_is_rejected(client, tenant):
    body = {"tenant_id": tenant["id"], "usage_type": "api_call", "quantity": 1}
    resp = client.post("/generate", json=body)  # no header at all
    assert resp.status_code == 422  # FastAPI's validation-at-the-boundary
