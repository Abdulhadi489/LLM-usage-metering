import os
import tempfile
import pytest
from fastapi.testclient import TestClient

# Point at a throwaway SQLite file BEFORE the app is imported, so
# app/db/database.py picks up this DB, not your real app.db.
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"

# Dummy Stripe test credentials — webhook SIGNATURE VERIFICATION is pure
# HMAC math against this secret, no network call, so tests can sign their
# own fake events with it (see tests/test_webhooks.py). Real Checkout
# session creation IS a network call — those tests mock it instead.
os.environ.setdefault("STRIPE_SECRET_KEY", "sk_test_dummy_for_tests")
os.environ.setdefault("STRIPE_WEBHOOK_SECRET", "whsec_dummy_for_tests")
os.environ.setdefault("STRIPE_PRICE_ID_PRO", "price_dummy_for_tests")

from app.main import app  # noqa: E402
from app.db.database import Base, engine, SessionLocal  # noqa: E402
from app.db.models import Tenant  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    """Fresh tables before every single test — tests never see each other's data."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def tenant(client):
    resp = client.post("/tenants", json={"name": "Test Tenant"})
    assert resp.status_code == 201
    return resp.json()


@pytest.fixture
def set_plan():
    """Test helper to move a tenant onto the Pro plan directly."""

    def _set(tenant_id: str, plan_id: str):
        db = SessionLocal()
        t = db.get(Tenant, tenant_id)
        t.plan_id = plan_id
        db.commit()
        db.close()

    return _set
