"""SePay webhook receiver — the automatic-sync counterpart to manual/CSV/OCR
transaction entry. Deliberately has NO HITL step (unlike src/api/proposals.py):
this is data sync from a source the user already authorized by linking their bank
account, not an AI-proposed change to review — same trust level as a CSV import
confirm, just triggered by SePay instead of the user clicking "Confirm".

Response contract is dictated by SePay, not by us: they only count a webhook as
delivered when we return HTTP 200/201 with body exactly {"success": true} within
30s (see developer.sepay.vn/vi/sepay-webhooks/tich-hop-webhook); anything else is
retried up to 7 times. So every payload we can make sense of — including a
duplicate delivery or a transaction we can't map to a user — still returns
{"success": true} to stop the retries; only actual auth failures and malformed
bodies return a non-2xx.
"""

import hashlib
import hmac
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db.base import get_db
from src.services.bank_sync import process_sepay_transaction

logger = logging.getLogger(__name__)

router = APIRouter()


def _verify_hmac(raw_body: bytes, timestamp: str | None, signature: str | None, secret: str) -> bool:
    """See developer.sepay.vn/vi/sepay-webhooks/xac-thuc: signed string is
    "{timestamp}.{raw_body}", HMAC-SHA256 with the dashboard-issued Secret Key,
    header value "sha256={hex}". Must sign the raw bytes SePay sent, not a
    re-serialized version of the parsed JSON (whitespace/key-order would differ)."""
    if not timestamp or not signature or not secret:
        return False
    signed_bytes = f"{timestamp}.".encode() + raw_body
    expected = "sha256=" + hmac.new(secret.encode(), signed_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def _verify_apikey(authorization_header: str | None, expected_key: str) -> bool:
    if not authorization_header or not expected_key or not authorization_header.startswith("Apikey "):
        return False
    return hmac.compare_digest(authorization_header[len("Apikey ") :], expected_key)


@router.post("/integrations/sepay/webhook")
async def sepay_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    raw_body = await request.body()

    if settings.sepay_webhook_auth_method == "apikey":
        authenticated = _verify_apikey(request.headers.get("Authorization"), settings.sepay_webhook_api_key)
    else:
        authenticated = _verify_hmac(
            raw_body,
            request.headers.get("X-SePay-Timestamp"),
            request.headers.get("X-SePay-Signature"),
            settings.sepay_webhook_secret,
        )
    if not authenticated:
        # Never log the header/secret values themselves — only that verification failed.
        logger.warning("SePay webhook rejected: invalid webhook credentials")
        raise HTTPException(status_code=401, detail="Invalid webhook credentials")

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        logger.warning("SePay webhook rejected: body is not valid JSON")
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    try:
        outcome = await process_sepay_transaction(db, payload)
    except ValueError as e:
        # Malformed/unrecognized payload shape — retrying won't fix it, so 400 (not 500)
        # tells SePay's dashboard this delivery needs a human look, without a retry storm.
        logger.warning("SePay webhook rejected: %s", e)
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception:
        logger.error("SePay webhook processing failed unexpectedly", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal error") from None

    logger.info("SePay webhook processed: status=%s", outcome.status)
    return {"success": True}
