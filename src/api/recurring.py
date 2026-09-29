from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.base import get_db
from src.db.models import RecurringStatus, RecurringTransaction, User
from src.models.schemas import RecurringTransactionOut
from src.services.auth import get_current_user

router = APIRouter()


async def _get_owned_recurring(db: AsyncSession, recurring_id: int, user_id: int) -> RecurringTransaction:
    row = await db.get(RecurringTransaction, recurring_id)
    if row is None or row.user_id != user_id:
        raise HTTPException(status_code=404, detail="Không tìm thấy giao dịch định kỳ")
    return row


@router.get("/recurring-transactions", response_model=list[RecurringTransactionOut])
async def list_recurring_transactions(
    status: RecurringStatus | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(RecurringTransaction).where(RecurringTransaction.user_id == user.id)
    if status is not None:
        stmt = stmt.where(RecurringTransaction.status == status)
    stmt = stmt.order_by(RecurringTransaction.next_expected_date)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.patch("/recurring-transactions/{recurring_id}/confirm", response_model=RecurringTransactionOut)
async def confirm_recurring_transaction(
    recurring_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    row = await _get_owned_recurring(db, recurring_id, user.id)
    row.status = RecurringStatus.confirmed
    await db.commit()
    await db.refresh(row)
    return row


@router.patch("/recurring-transactions/{recurring_id}/dismiss", response_model=RecurringTransactionOut)
async def dismiss_recurring_transaction(
    recurring_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    row = await _get_owned_recurring(db, recurring_id, user.id)
    row.status = RecurringStatus.dismissed
    await db.commit()
    await db.refresh(row)
    return row
