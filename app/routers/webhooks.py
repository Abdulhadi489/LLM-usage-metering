from fastapi import APIRouter, Depends, Request, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.services.billing_service import handle_webhook_event, WebhookError

router = APIRouter()


@router.post("/webhooks/stripe")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Stripe sends the raw request body + a `Stripe-Signature` header. We must
    read the RAW bytes (not a parsed JSON body) because the signature is
    computed over the exact original bytes — re-serializing parsed JSON can
    change whitespace and break verification.
    """
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")

    try:
        result = handle_webhook_event(db, payload, sig_header)
    except WebhookError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return result
