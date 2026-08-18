from fastapi import FastAPI

from app.routers import usage, billing, webhooks

# NOTE: table creation is now handled by Alembic migrations, not
# create_all() here. Run `alembic upgrade head` before starting the server
# (see README). This is the real "schema as migrations" — create_all() was
# a dev-speed shortcut used through Phase 3; a real migration history is
# what a production system (and this brief's shared requirements) actually
# wants.

app = FastAPI(title="Usage Metering & Billing Engine")

app.include_router(billing.router, tags=["billing"])
app.include_router(usage.router, tags=["usage"])
app.include_router(webhooks.router, tags=["webhooks"])


@app.get("/health")
def health():
    return {"status": "ok"}
