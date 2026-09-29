from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.base import get_db
from src.db.models import Transaction, TxSource, TxType, User
from src.models.schemas import CashAccountOut, CashAccountUpdate, WalletOut, WalletTransferRequest
from src.services.auth import get_current_user
from src.services.wallet import (
    get_cash_balance,
    get_goal_committed_amount,
    get_or_create_cash_account,
    get_wallet_balance,
)

router = APIRouter()


async def _wallet_out(db: AsyncSession, user_id: int) -> WalletOut:
    cash_account = await get_or_create_cash_account(db, user_id)
    balance = await get_wallet_balance(db, user_id)
    committed = await get_goal_committed_amount(db, user_id)
    return WalletOut(
        user_id=user_id,
        balance=balance,
        available_balance=balance - committed,
        cash=CashAccountOut(
            id=cash_account.id,
            name=cash_account.name,
            opening_balance=cash_account.opening_balance,
            balance=await get_cash_balance(db, user_id, cash_account),
        ),
    )


@router.get("/wallet", response_model=WalletOut)
async def get_wallet(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    return await _wallet_out(db, user.id)


@router.put("/wallet/cash-account", response_model=WalletOut)
async def update_cash_account(
    payload: CashAccountUpdate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    cash_account = await get_or_create_cash_account(db, user.id)
    cash_account.opening_balance = payload.opening_balance
    await db.commit()
    return await _wallet_out(db, user.id)


@router.post("/wallet/transfer", response_model=WalletOut)
async def transfer_wallet_mock(
    payload: WalletTransferRequest, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    """MOCK top-up/withdraw — simulates money moving into or out of the wallet from
    outside the app (no real payment provider is involved). Recorded as an ordinary
    income (direction="in") or expense (direction="out") transaction, so it shows up in
    the dashboard/reports exactly like any other transaction — there's no separate
    "wallet money" that the rest of the app can't see."""
    is_deposit = payload.direction == "in"
    db.add(
        Transaction(
            user_id=user.id,
            tx_date=date.today(),
            description="Nạp tiền vào ví (mock)" if is_deposit else "Rút tiền khỏi ví (mock)",
            type=TxType.thu if is_deposit else TxType.chi,
            amount=payload.amount if is_deposit else -payload.amount,
            note=payload.note,
            source=TxSource.manual,
        )
    )
    await db.commit()
    return await _wallet_out(db, user.id)
