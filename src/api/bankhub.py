"""SePay Bank Hub — self-service counterpart to src/api/bank_accounts.py (which only
lets a user pick from accounts an admin already added to one shared SePay merchant).
Here, each FinMate user maps to their own Bank Hub "company" (created lazily on their
first link attempt); they link/unlink/reconnect THEIR OWN bank account through a
hosted iframe flow SePay serves, with no admin involvement.

Ownership rules mirror src/api/bank_accounts.py exactly (see its module docstring
history): a BankAccount row, once claimed by a user, never becomes claimable by
anyone else, even after disconnect — only the original owner can reconnect it.
"""

import hmac
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db.base import get_db
from src.db.models import BankAccount, BankConnectionStatus, BankProvider, User
from src.models.schemas import BankAccountOut, BankHubLinkTokenOut
from src.services.auth import get_current_user
from src.services.bank_sync import hash_account_number, mask_account_number, process_bankhub_transaction
from src.services.bankhub_client import BankHubApiError, create_company, create_link_token, list_company_bank_accounts

logger = logging.getLogger(__name__)

router = APIRouter()


async def _get_or_create_company_xid(db: AsyncSession, user: User) -> str:
    # Re-fetch (a no-op extra query once `user` is already in db's identity map) rather
    # than trusting the `user` object's own bankhub_company_xid — it may have been
    # loaded before a concurrent request on the same user finished setting it.
    current = await db.get(User, user.id)
    if current.bankhub_company_xid:
        return current.bankhub_company_xid
    xid = await create_company(current.full_name or f"FinMate user #{current.id}")
    current.bankhub_company_xid = xid
    await db.commit()
    return xid


@router.post("/bankhub/link-token", response_model=BankHubLinkTokenOut)
async def create_bankhub_link_token(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        company_xid = await _get_or_create_company_xid(db, user)
        data = await create_link_token(company_xid, purpose="LINK_BANK_ACCOUNT")
    except BankHubApiError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e

    hosted_link_url = data.get("hosted_link_url")
    if not hosted_link_url:
        raise HTTPException(status_code=502, detail="Bank Hub không trả về hosted_link_url")
    return BankHubLinkTokenOut(hosted_link_url=hosted_link_url, expires_at=data.get("expires_at"))


@router.post("/bankhub/sync", response_model=list[BankAccountOut])
async def sync_bankhub_accounts(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Called after the hosted iframe reports success — the SDK callback only carries
    account_number/account_type (see developer.sepay.vn/en/bankhub/sdk), not enough to
    create a BankAccount row, so we re-fetch the company's accounts from Bank Hub and
    reconcile them into FinMate's own table."""
    current = await db.get(User, user.id)
    if not current.bankhub_company_xid:
        return []

    try:
        remote_accounts = await list_company_bank_accounts(current.bankhub_company_xid)
    except BankHubApiError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e

    for acc in remote_accounts:
        xid = str(acc.get("xid") or "")
        account_number = str(acc.get("account_number") or "")
        if not xid or not account_number or not acc.get("active"):
            continue

        existing = await db.scalar(
            select(BankAccount).where(
                BankAccount.provider == BankProvider.sepay_bankhub, BankAccount.sepay_bank_account_id == xid
            )
        )
        if existing is not None and existing.user_id != user.id:
            # Claimed by someone else already (shouldn't happen — Bank Hub scopes
            # accounts to one company/user — but never silently reassign ownership).
            logger.warning("Bank Hub account xid=%s belongs to user_id=%s, not %s", xid, existing.user_id, user.id)
            continue

        accumulated = acc.get("accumulated")
        has_real_balance = isinstance(accumulated, (int, float)) and accumulated != 0

        if existing is not None:
            existing.bank_name = acc.get("brand_name") or "Ngân hàng"
            existing.account_number_masked = mask_account_number(account_number)
            existing.account_number_hash = hash_account_number(account_number)
            existing.current_balance = int(accumulated) if has_real_balance else None
            existing.balance_source = "real" if has_real_balance else None
            existing.connection_status = BankConnectionStatus.connected
        else:
            db.add(
                BankAccount(
                    user_id=user.id,
                    provider=BankProvider.sepay_bankhub,
                    bank_name=acc.get("brand_name") or "Ngân hàng",
                    account_number_masked=mask_account_number(account_number),
                    account_number_hash=hash_account_number(account_number),
                    sepay_bank_account_id=xid,
                    current_balance=int(accumulated) if has_real_balance else None,
                    balance_source="real" if has_real_balance else None,
                )
            )
    await db.commit()

    rows = (
        await db.scalars(
            select(BankAccount).where(
                BankAccount.user_id == user.id, BankAccount.connection_status == BankConnectionStatus.connected
            )
        )
    ).all()
    return rows


@router.post("/integrations/sepay/bankhub/webhook")
async def bankhub_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    """Balance Change IPN — see developer.sepay.vn/en/bankhub/thong-bao-bien-dong-so-du.
    Auth is a static "Authorization: Apikey <key>" header (the "Notify API Key" set on
    the Bank Hub dashboard), not HMAC like the classic webhook (src/api/sepay.py)."""
    settings = get_settings()
    expected_key = settings.sepay_bankhub_notify_api_key
    authorization = request.headers.get("Authorization", "")

    authenticated = bool(expected_key) and authorization.startswith("Apikey ") and hmac.compare_digest(
        authorization[len("Apikey ") :], expected_key
    )
    if not authenticated:
        logger.warning("Bank Hub webhook rejected: invalid Notify API Key")
        raise HTTPException(status_code=401, detail="Invalid webhook credentials")

    try:
        payload = json.loads(await request.body())
    except json.JSONDecodeError:
        logger.warning("Bank Hub webhook rejected: body is not valid JSON")
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    try:
        outcome = await process_bankhub_transaction(db, payload)
    except ValueError as e:
        logger.warning("Bank Hub webhook rejected: %s", e)
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception:
        logger.error("Bank Hub webhook processing failed unexpectedly", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal error") from None

    logger.info("Bank Hub webhook processed: status=%s", outcome.status)
    return {"success": True}
