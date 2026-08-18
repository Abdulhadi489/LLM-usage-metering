from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Tenant
from app.schemas.usage import TenantCreate, TenantOut
from app.schemas.billing import CheckoutRequest, CheckoutResponse
from app.routers.deps import get_tenant_or_404
from app.services.billing_service import create_checkout_session

router = APIRouter()


@router.post("/tenants", response_model=TenantOut, status_code=201)
def create_tenant(body: TenantCreate, db: Session = Depends(get_db)):
    """Creates a tenant on the Free plan."""
    tenant = Tenant(name=body.name, plan_id="free")
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


@router.post("/billing/checkout", response_model=CheckoutResponse)
def create_checkout(body: CheckoutRequest, db: Session = Depends(get_db)):
    """
    Creates a Stripe test-mode Checkout session for this tenant to upgrade
    to Pro. The tenant's plan doesn't change here — it changes only once the
    checkout.session.completed webhook arrives, verified, in webhooks.py.
    """
    tenant = get_tenant_or_404(db, body.tenant_id)
    url = create_checkout_session(tenant)
    return CheckoutResponse(checkout_url=url)
