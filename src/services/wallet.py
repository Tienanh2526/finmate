from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import CashAccount, Goal, Transaction, TxStatus


async def get_or_create_cash_account(db: AsyncSession, user_id: int) -> CashAccount:
    """Lazily provisions the user's single cash pocket on first use — same pattern as
    users.bankhub_company_xid — rather than backfilling one for every existing user at
    migration time."""
    account = await db.scalar(select(CashAccount).where(CashAccount.user_id == user_id))
    if account is not None:
        return account
    account = CashAccount(user_id=user_id)
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return account


async def get_cash_balance(db: AsyncSession, user_id: int, cash_account: CashAccount | None = None) -> int:
    """opening_balance (a one-time correction for cash the user already had before
    tracking it in Finmate) plus every settled transaction explicitly tagged as cash.

    Deliberately does NOT exclude internal transfers the way spending/income reports do
    (see analytics.py's _REAL_MONEY_FILTERS) — a transfer really does move money into or
    out of THIS specific pot, so excluding it here would misstate the pot's own balance
    even though it correctly nets to zero on the whole-wallet total. Only non-settled
    (`cho_xu_ly`/`that_bai`) rows are excluded, since that money hasn't actually moved."""
    account = cash_account or await get_or_create_cash_account(db, user_id)
    tx_sum = await db.scalar(
        select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.user_id == user_id,
            Transaction.cash_account_id == account.id,
            Transaction.status == TxStatus.hoan_thanh,
        )
    )
    return account.opening_balance + int(tx_sum or 0)


async def get_goal_committed_amount(db: AsyncSession, user_id: int, exclude_goal_id: int | None = None) -> int:
    """Sum of the REMAINING (not-yet-saved) amount across every goal that has a
    deadline — `max(0, target_amount - saved_amount)` per goal, not `saved_amount`
    itself. A goal commits you to finding this much money by its deadline from the
    moment it's created (saved_amount=0 → the full target is committed); contributing
    toward it later shrinks the remaining gap, which is why `available_balance` (see
    get_wallet_balance) rises as you contribute even though the real wallet balance
    doesn't change — contributing never moves real money (see contribute_to_goal /
    PATCH /goals/{id}/contribute), it only shrinks how much of this goal is still
    unfunded. Goals with no deadline are excluded — same "no deadline = no time-bound
    commitment" rule frontend/lib/analytics.ts's computeCashFlow already uses for
    goalTarget, kept consistent here.

    exclude_goal_id: pass the goal being edited/feasibility-checked so its own
    (possibly stale, pre-edit) remaining amount isn't double-counted against itself."""
    filters = [Goal.user_id == user_id, Goal.deadline.is_not(None)]
    if exclude_goal_id is not None:
        filters.append(Goal.id != exclude_goal_id)
    rows = (await db.execute(select(Goal.target_amount, Goal.saved_amount).where(*filters))).all()
    return sum(max(0, target - saved) for target, saved in rows)


async def get_wallet_balance(db: AsyncSession, user_id: int) -> int:
    """The (mocked) wallet balance IS the account balance — once every transaction
    (manual entry, CSV import, OCR, AI-agent proposal, or wallet transfer) is treated as
    money that moved through the wallet, there's no separate ledger left to keep in
    sync. `Transaction.amount` is already signed (positive = thu, negative = chi), so
    the balance is the transaction sum plus the cash account's opening_balance — a
    one-time correction for money the user already had before their first transaction
    in Finmate (otherwise importing e.g. one month of a bank statement would compute a
    balance that's just that month's net flow, not the real account balance). Same
    "compute live, never store a derived number" principle the app already uses for
    `budget.spent`.

    Only excludes non-settled rows (see get_cash_balance's docstring) — an internal
    transfer's two legs already net to zero in this whole-account sum on their own, so
    excluding them explicitly would be redundant, not wrong, but the status filter is
    NOT redundant: a pending/failed row hasn't actually moved money yet."""
    tx_sum = await db.scalar(
        select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.user_id == user_id, Transaction.status == TxStatus.hoan_thanh
        )
    )
    cash_account = await get_or_create_cash_account(db, user_id)
    return int(tx_sum or 0) + cash_account.opening_balance
