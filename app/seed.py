"""
Creates one demo tenant sitting 5 calls away from its Free-plan quota, so you
can manually watch it hit the exact boundary. Run with: python -m app.seed

Assumes `alembic upgrade head` has already been run — this script no longer
creates tables itself (see app/main.py for why).
"""
from app.db.database import SessionLocal
from app.db.models import Tenant, UsageEvent

db = SessionLocal()

tenant = Tenant(name="Demo Tenant", plan_id="free")
db.add(tenant)
db.commit()
db.refresh(tenant)

db.add(
    UsageEvent(
        tenant_id=tenant.id,
        idempotency_key="seed-bulk-api-calls",
        usage_type="api_call",
        quantity=995,
    )
)
db.commit()

# Read these out BEFORE closing the session — once closed, SQLAlchemy can no
# longer lazily reload attributes off `tenant`, and touching them raises
# DetachedInstanceError.
tenant_id, tenant_name, tenant_plan = tenant.id, tenant.name, tenant.plan_id
db.close()

print(f"Seeded tenant: {tenant_id}")
print(f"  name={tenant_name}  plan={tenant_plan}")
print("  995/1000 API calls used this month.")
print("  Send 5 more via POST /generate (each with a new Idempotency-Key)")
print("  to watch it hit the exact 1,000 boundary, then a 6th to see the 402.")
