"""Manual counterpart to the SePay webhook: lets a user pick which bank account
(already added to the app's single SePay merchant account — see
src/services/sepay_client.py) is theirs. This is the real, non-mocked linking
flow — it calls SePay's own GET /v2/bank-accounts, it doesn't fabricate accounts."""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.base import get_db
from src.db.models import BankAccount, BankConnectionStatus, BankProvider, User
from src.models.schemas import BankAccountLinkRequest, BankAccountOut, SepayAvailableAccountOut
from src.services.auth import get_current_user
from src.services.bank_sync import hash_account_number, mask_account_number
from src.services.sepay_client import SepayApiError, list_sepay_bank_accounts

router = APIRouter()


@router.get("/bank-accounts", response_model=list[BankAccountOut])
async def list_bank_accounts(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    rows = (
        await db.scalars(
            select(BankAccount).where(
                BankAccount.user_id == user.id, BankAccount.connection_status == BankConnectionStatus.connected
            )
        )
    ).all()
    return rows


@router.get("/bank-accounts/sepay/lookup", response_model=SepayAvailableAccountOut | None)
async def lookup_sepay_account(
    account_number: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    """Find ONE bank account by its exact number among the app's SePay merchant
    account. Deliberately not a browsable list: since every account here is real
    (single shared SePay merchant, not per-user OAuth), a user should only ever be
    able to find the account they already know the number of — not see everyone
    else's. Returns null (never a list) whether the number doesn't exist in SePay
    at all or already belongs to someone else / is already connected, so neither
    case reveals more than the other. The one exception is the querying user's own
    DISCONNECTED account: no privacy leak in telling users about their own former
    account, and this is what lets them find it again to reconnect (see
    unlink_bank_account below — unlink is a soft-release, not a delete)."""
    cleaned = account_number.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Vui lòng nhập số tài khoản")

    try:
        raw_accounts = await list_sepay_bank_accounts()
    except SepayApiError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e

    match = next((acc for acc in raw_accounts if str(acc.get("account_number") or "").strip() == cleaned), None)
    if match is None:
        return None

    sepay_id = str(match.get("id"))
    existing = await db.scalar(select(BankAccount).where(BankAccount.sepay_bank_account_id == sepay_id))
    if existing is not None and (
        existing.user_id != user.id or existing.connection_status == BankConnectionStatus.connected
    ):
        return None

    return SepayAvailableAccountOut(
        sepay_bank_account_id=sepay_id,
        bank_name=match.get("bank_full_name") or match.get("bank_short_name") or "Ngân hàng",
        account_number_masked=mask_account_number(cleaned),
    )


@router.post("/bank-accounts/link", response_model=BankAccountOut)
async def link_bank_account(
    payload: BankAccountLinkRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    existing = await db.scalar(
        select(BankAccount).where(BankAccount.sepay_bank_account_id == payload.sepay_bank_account_id)
    )
    # A previously-claimed account never becomes claimable by anyone else, even
    # after the original owner disconnects it — see unlink_bank_account below.
    if existing is not None and existing.user_id != user.id:
        raise HTTPException(status_code=409, detail="Tài khoản này đã được liên kết với người dùng khác")
    if existing is not None and existing.connection_status == BankConnectionStatus.connected:
        raise HTTPException(status_code=409, detail="Tài khoản này đã được liên kết")

    try:
        raw_accounts = await list_sepay_bank_accounts()
    except SepayApiError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e

    match = next((acc for acc in raw_accounts if str(acc.get("id")) == payload.sepay_bank_account_id), None)
    if match is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản này trong SePay")

    account_number = str(match.get("account_number") or "")
    if not account_number:
        raise HTTPException(status_code=502, detail="SePay không trả về số tài khoản cho mục này")

    accumulated = match.get("accumulated")
    has_real_balance = isinstance(accumulated, (int, float)) and accumulated != 0

    if existing is not None:
        # Reconnecting the same user's previously-disconnected account — reuse the
        # row (the sepay_bank_account_id unique constraint forbids a second one).
        existing.bank_name = match.get("bank_full_name") or match.get("bank_short_name") or "Ngân hàng"
        existing.account_number_masked = mask_account_number(account_number)
        existing.account_number_hash = hash_account_number(account_number)
        existing.current_balance = int(accumulated) if has_real_balance else None
        existing.balance_source = "real" if has_real_balance else None
        existing.connection_status = BankConnectionStatus.connected
        await db.commit()
        await db.refresh(existing)
        response.status_code = 200
        return existing

    bank_account = BankAccount(
        user_id=user.id,
        provider=BankProvider.sepay,
        bank_name=match.get("bank_full_name") or match.get("bank_short_name") or "Ngân hàng",
        account_number_masked=mask_account_number(account_number),
        account_number_hash=hash_account_number(account_number),
        sepay_bank_account_id=payload.sepay_bank_account_id,
        current_balance=int(accumulated) if has_real_balance else None,
        balance_source="real" if has_real_balance else None,
    )
    db.add(bank_account)
    await db.commit()
    await db.refresh(bank_account)
    response.status_code = 201
    return bank_account


@router.delete("/bank-accounts/{bank_account_id}", status_code=204)
async def unlink_bank_account(
    bank_account_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    bank_account = await db.get(BankAccount, bank_account_id)
    if bank_account is None or bank_account.user_id != user.id:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản")
    # Soft-release, not delete: the sepay_bank_account_id unique constraint means a
    # hard delete would free this real bank account for any other user to claim
    # while the underlying SePay connection is still live — a full account
    # takeover, not just a UI toggle. See lookup_sepay_account above for how the
    # original owner finds it again to reconnect.
    bank_account.connection_status = BankConnectionStatus.disconnected
    await db.commit()
