from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.db.models import Tenant


def get_tenant_or_404(db: Session, tenant_id: str) -> Tenant:
    tenant = db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(
            status_code=404, detail=f"No tenant with id {tenant_id}")
    return tenant
