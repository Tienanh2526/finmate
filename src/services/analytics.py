from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import Category, Transaction, TxStatus, TxType
from src.services.period import period_bounds

# Shared "this row is real, settled money" gate — excludes transactions that haven't
# actually settled (cho_xu_ly/that_bai; see models.py's TxStatus — infrastructure ahead
# of an active-payment feature, no creation path reaches these today) and internal
# transfers between the user's own accounts (not real income or expense at all, unlike a
# refund which nets against its original chi rather than being excluded outright).
# Applied to every income/expense aggregation query in this file (and, where a query
# can't go through one of these helpers, imported directly by callers like ui_tools.py)
# so it doesn't have to be remembered independently at each call site. NOT for balance
# queries (src/services/wallet.py) — a specific account's balance must still reflect an
# internal transfer's own leg, only the status half of this applies there.
REAL_MONEY_FILTERS = (Transaction.status == TxStatus.hoan_thanh, Transaction.is_internal_transfer.is_(False))

WEEK_BUCKET_DAY_RANGES = ["1-7", "8-14", "15-21", "22-cuối tháng"]

# A single month's clustering is easily coincidence (one big purchase) — require at
# least this many completed months before trusting a day-of-month pattern.
MIN_MONTHS_FOR_PATTERN = 2

# A bucket must run at least this many % above the user's own per-bucket average to
# be worth flagging as "your usual overspend window".
PATTERN_THRESHOLD_PCT = 30

# Payday inference: a day-of-month counts as "the same payday" if income lands within
# this many days of it (salary/allowance dates drift slightly month to month — a
# weekend/holiday shift, a few days' processing delay — so an exact-day match would
# miss the pattern most of the time).
PAYDAY_DAY_TOLERANCE = 3
PAYDAY_MIN_OCCURRENCES = 2

# How many days right after payday count as the "just got paid" window, and how much
# higher spending has to run in that window vs the rest of the month to be worth
# flagging.
PAYDAY_SPIKE_WINDOW_DAYS = 5
PAYDAY_SPIKE_THRESHOLD_PCT = 30

# A burst of several small purchases in a short window is a common impulse/emotional
# spending signature (many small buys in quick succession, rather than one big one).
SMALL_PURCHASE_MAX_AMOUNT = 100_000
SMALL_PURCHASE_STREAK_WINDOW_DAYS = 3
SMALL_PURCHASE_STREAK_MIN_COUNT = 4


def _week_bucket(day: int) -> int:
    """Maps day-of-month (1-31) to one of 4 week buckets — day 22 onward all fold into
    the last bucket so a 31-day month's extra days don't get their own sparse bucket."""
    return min((day - 1) // 7, 3)


async def category_spent_range(
    session: AsyncSession, user_id: int, category_id: int | None, start: date, end: date
) -> int:
    """Net chi (expense) total for one category over a date range — or, when
    category_id is None, across ALL categories (used for the overall/total budget).

    "Net" means gross chi minus any linked refunds: `thu` rows whose
    linked_transaction_id points at one of the chi rows counted here (see
    Transaction.linked_transaction_id). A refund is matched by which chi transaction
    it corrects, not by its own date — so re-checking a past period after a later
    refund shows the corrected number, the same way a real ledger would. Floored at 0
    so an over-refund (edge case, not expected in normal use) can't show negative
    spend."""
    filters = [
        Transaction.user_id == user_id, Transaction.type == TxType.chi, Transaction.tx_date.between(start, end),
        *REAL_MONEY_FILTERS,
    ]
    if category_id is not None:
        filters.append(Transaction.category_id == category_id)
    chi_ids = select(Transaction.id).where(*filters)

    gross = await session.scalar(
        select(func.coalesce(func.sum(func.abs(Transaction.amount)), 0)).where(Transaction.id.in_(chi_ids))
    )
    refunded = await session.scalar(
        select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.type == TxType.thu, Transaction.linked_transaction_id.in_(chi_ids), *REAL_MONEY_FILTERS
        )
    )
    return max(int(gross or 0) - int(refunded or 0), 0)


async def net_chi_rows(
    session: AsyncSession, user_id: int, category_id: int | None = None,
    start: date | None = None, end: date | None = None,
) -> list[tuple[date, int]]:
    """(tx_date, net_amount) for every `chi` transaction in scope, each already netted
    against its own linked refunds (same rule as category_spent_range) — for callers
    building a per-month/per-day time series (the AI chat's chart tools) who need one
    netted number per transaction rather than one pre-aggregated total. category_id=None
    means all categories; start/end=None means no date bound on the chi side."""
    filters = [Transaction.user_id == user_id, Transaction.type == TxType.chi, *REAL_MONEY_FILTERS]
    if category_id is not None:
        filters.append(Transaction.category_id == category_id)
    if start is not None and end is not None:
        filters.append(Transaction.tx_date.between(start, end))
    rows = (await session.execute(select(Transaction.id, Transaction.tx_date, Transaction.amount).where(*filters))).all()
    if not rows:
        return []

    chi_ids = [row[0] for row in rows]
    refund_rows = (
        await session.execute(
            select(Transaction.linked_transaction_id, Transaction.amount).where(
                Transaction.type == TxType.thu, Transaction.linked_transaction_id.in_(chi_ids), *REAL_MONEY_FILTERS
            )
        )
    ).all()
    refunded: dict[int, int] = {}
    for linked_id, amount in refund_rows:
        refunded[linked_id] = refunded.get(linked_id, 0) + amount

    return [(tx_date, max(abs(amount) - refunded.get(tx_id, 0), 0)) for tx_id, tx_date, amount in rows]


async def income_expense_totals_range(session: AsyncSession, user_id: int, start: date, end: date) -> tuple[int, int]:
    """(total_income, total_expense) for an arbitrary inclusive date range — the
    range-based counterpart of `income_expense_totals`, for callers that need something
    other than a whole calendar month (e.g. a custom day range, or a period-vs-period
    comparison). Income excludes `thu` rows that are linked refunds (they're a reversal
    of an earlier expense, not new income); expense is netted the same way via
    `category_spent_range`."""
    income = await session.scalar(
        select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.user_id == user_id,
            Transaction.type == TxType.thu,
            Transaction.tx_date.between(start, end),
            Transaction.linked_transaction_id.is_(None),
            *REAL_MONEY_FILTERS,
        )
    )
    expense = await category_spent_range(session, user_id, None, start, end)
    return int(income or 0), expense


async def income_expense_totals(session: AsyncSession, user_id: int, period: str) -> tuple[int, int]:
    """(total_income, total_expense) for one calendar month, both summed in SQL —
    the one code path every tool/report that needs a real monthly total should call,
    so the numbers can't drift between callers."""
    start, end = period_bounds(period)
    return await income_expense_totals_range(session, user_id, start, end)


async def spending_by_category_range(
    session: AsyncSession, user_id: int, start: date, end: date
) -> list[tuple[str, int, str]]:
    """(category_name, total_expense, color) for an arbitrary inclusive date range,
    sorted by total desc — the range-based counterpart of `spending_by_category`, for
    callers that need something other than whole calendar month(s) (e.g. a custom day
    range, or one side of a period-vs-period comparison). Uncategorized transactions
    (category_id NULL) group under "Khác", matching how the rest of the app treats
    them. Each category's total is netted against any linked refunds the same way
    `category_spent_range` does, so a fully-refunded category doesn't show up as real
    spend (its slice is dropped once netted to 0)."""
    rows = (
        await session.execute(
            select(Transaction, Category.name, Category.color)
            .outerjoin(Category, Transaction.category_id == Category.id)
            .where(
                Transaction.user_id == user_id,
                Transaction.type == TxType.chi,
                Transaction.tx_date.between(start, end),
                *REAL_MONEY_FILTERS,
            )
        )
    ).all()

    totals: dict[str, list] = {}
    chi_id_to_name: dict[int, str] = {}
    for tx, cat_name, cat_color in rows:
        name = cat_name or "Khác"
        bucket = totals.setdefault(name, [0, cat_color or "#94a3b8"])
        bucket[0] += abs(tx.amount)
        chi_id_to_name[tx.id] = name

    if chi_id_to_name:
        refund_rows = (
            await session.execute(
                select(Transaction.linked_transaction_id, Transaction.amount).where(
                    Transaction.type == TxType.thu,
                    Transaction.linked_transaction_id.in_(chi_id_to_name.keys()),
                    *REAL_MONEY_FILTERS,
                )
            )
        ).all()
        for linked_id, refund_amount in refund_rows:
            name = chi_id_to_name[linked_id]
            totals[name][0] = max(totals[name][0] - refund_amount, 0)

    return sorted(
        ((name, total, color) for name, (total, color) in totals.items() if total > 0), key=lambda t: -t[1]
    )


async def spending_by_category(
    session: AsyncSession, user_id: int, period: str, end_period: str | None = None
) -> list[tuple[str, int, str]]:
    """(category_name, total_expense, color) for one calendar month (or, when
    `end_period` is given, the inclusive range [period, end_period]), sorted by total
    desc."""
    start = period_bounds(period)[0]
    end = period_bounds(end_period or period)[1]
    return await spending_by_category_range(session, user_id, start, end)


async def recent_monthly_averages(
    session: AsyncSession, user_id: int, max_months: int = 3, exclude_period: str | None = None
) -> tuple[list[str], int, dict[str, int]]:
    """Average monthly income and average monthly expense-per-category, over the most
    recent `max_months` calendar months that actually have transaction data — months
    with zero transactions are skipped rather than diluting the average toward zero.

    `exclude_period` ("YYYY-MM") should be the caller's own idea of "today"'s month —
    a still-in-progress month is naturally lower than a complete one, so leaving it in
    would drag a "typical month" baseline down. Deliberately not resolved via
    `date.today()` in here: the caller already knows "today" (and may need to fake it
    in tests), so this stays a pure function of its inputs instead of a second,
    independently-mockable clock.

    Returns (months_used, avg_monthly_income, avg_expense_by_category); an empty
    months_used means there's no transaction history at all to average, which callers
    should surface as "insufficient data" rather than simulating on a made-up baseline."""
    income_rows = (
        await session.execute(
            select(Transaction.tx_date, Transaction.amount).where(
                Transaction.user_id == user_id,
                Transaction.type == TxType.thu,
                Transaction.linked_transaction_id.is_(None),
                *REAL_MONEY_FILTERS,
            )
        )
    ).all()
    expense_rows = (
        await session.execute(
            select(Transaction.id, Transaction.tx_date, Transaction.amount, Category.name)
            .outerjoin(Category, Transaction.category_id == Category.id)
            .where(Transaction.user_id == user_id, Transaction.type == TxType.chi, *REAL_MONEY_FILTERS)
        )
    ).all()

    all_months = {tx_date.strftime("%Y-%m") for tx_date, _ in income_rows} | {
        tx_date.strftime("%Y-%m") for _, tx_date, _, _ in expense_rows
    }
    all_months.discard(exclude_period)
    months_with_data = sorted(all_months)[-max_months:]
    if not months_with_data:
        return [], 0, {}
    month_set = set(months_with_data)

    income_total = sum(amount for tx_date, amount in income_rows if tx_date.strftime("%Y-%m") in month_set)

    # Net each chi row against its own linked refunds (same rule as category_spent_range)
    # before bucketing by category — a fully-refunded purchase shouldn't inflate the
    # category's "typical spend" baseline any more than it should inflate a live total.
    in_scope_ids = [tx_id for tx_id, tx_date, _, _ in expense_rows if tx_date.strftime("%Y-%m") in month_set]
    refunded: dict[int, int] = {}
    if in_scope_ids:
        refund_rows = (
            await session.execute(
                select(Transaction.linked_transaction_id, Transaction.amount).where(
                    Transaction.type == TxType.thu,
                    Transaction.linked_transaction_id.in_(in_scope_ids),
                    *REAL_MONEY_FILTERS,
                )
            )
        ).all()
        for linked_id, refund_amount in refund_rows:
            refunded[linked_id] = refunded.get(linked_id, 0) + refund_amount

    expense_totals: dict[str, int] = {}
    for tx_id, tx_date, amount, cat_name in expense_rows:
        if tx_date.strftime("%Y-%m") not in month_set:
            continue
        name = cat_name or "Khác"
        net_amount = max(abs(amount) - refunded.get(tx_id, 0), 0)
        expense_totals[name] = expense_totals.get(name, 0) + net_amount

    n = len(months_with_data)
    avg_income = round(income_total / n)
    avg_expense_by_category = {name: round(total / n) for name, total in expense_totals.items()}
    return months_with_data, avg_income, avg_expense_by_category


async def detect_overspend_pattern(
    session: AsyncSession, user_id: int, max_months: int = 3, exclude_period: str | None = None
) -> dict | None:
    """Buckets a user's own real chi transactions from recent completed months into 4
    week-of-month windows and flags whichever one runs notably above their own
    per-bucket baseline — a personalized, code-computed pattern derived straight from
    their transaction history, not a guess and not a trained model.

    `exclude_period` follows the same convention as `recent_monthly_averages`: pass
    the caller's own idea of "today"'s month so an in-progress month doesn't skew it.

    Returns None when there isn't enough history (< MIN_MONTHS_FOR_PATTERN completed
    months) or no bucket stands out past PATTERN_THRESHOLD_PCT."""
    rows = await net_chi_rows(session, user_id)

    all_months = {tx_date.strftime("%Y-%m") for tx_date, _ in rows}
    all_months.discard(exclude_period)
    months_used = sorted(all_months)[-max_months:]
    if len(months_used) < MIN_MONTHS_FOR_PATTERN:
        return None
    month_set = set(months_used)

    bucket_totals = [0, 0, 0, 0]
    for tx_date, net_amount in rows:
        if tx_date.strftime("%Y-%m") not in month_set:
            continue
        bucket_totals[_week_bucket(tx_date.day)] += net_amount

    n = len(months_used)
    bucket_avgs = [round(total / n) for total in bucket_totals]
    overall_avg = sum(bucket_avgs) / 4
    if overall_avg <= 0:
        return None

    top_bucket = max(range(4), key=lambda b: bucket_avgs[b])
    pct_above = round((bucket_avgs[top_bucket] - overall_avg) / overall_avg * 100)
    if pct_above < PATTERN_THRESHOLD_PCT:
        return None

    return {
        "months_used": months_used,
        "bucket": top_bucket,
        "day_range": WEEK_BUCKET_DAY_RANGES[top_bucket],
        "avg_amount": bucket_avgs[top_bucket],
        "baseline_avg": round(overall_avg),
        "pct_above_baseline": pct_above,
    }


async def detect_payday(session: AsyncSession, user_id: int) -> int | None:
    """Infers the user's recurring income day-of-month (salary, allowance from parents,
    etc.) straight from their own income transaction history — nothing asked of the
    user. Returns None when there isn't a consistent pattern yet (too little history,
    or genuinely irregular income like freelance work).

    Clusters income transactions by day-of-month: the anchor day is whichever one
    collects the most transactions within +/- PAYDAY_DAY_TOLERANCE days, so a payday
    landing on the 4th one month and the 6th the next both count as the same cycle
    instead of requiring an exact day match."""
    rows = (
        await session.execute(
            select(Transaction.tx_date).where(
                Transaction.user_id == user_id,
                Transaction.type == TxType.thu,
                Transaction.linked_transaction_id.is_(None),
                *REAL_MONEY_FILTERS,
            )
        )
    ).all()
    days = [tx_date.day for (tx_date,) in rows]
    if len(days) < PAYDAY_MIN_OCCURRENCES:
        return None

    best_day, best_count = None, 0
    for candidate in sorted(set(days)):
        count = sum(1 for d in days if abs(d - candidate) <= PAYDAY_DAY_TOLERANCE)
        if count > best_count:
            best_day, best_count = candidate, count
    if best_count < PAYDAY_MIN_OCCURRENCES:
        return None
    return best_day


async def detect_payday_spending_spike(
    session: AsyncSession, user_id: int, max_months: int = 3, exclude_period: str | None = None
) -> dict | None:
    """Compares chi spending in the PAYDAY_SPIKE_WINDOW_DAYS right after the user's own
    detected payday against their average daily spending the rest of the month — the
    "vung tay ngay vua nhan luong" pattern. Code-computed off real transactions, same
    principle as detect_overspend_pattern; the only difference is the window is anchored
    to the user's own inferred payday instead of a fixed calendar week.

    Simplification: the window is clamped to day 31 rather than wrapping into next
    month for a payday very late in the month (e.g. day 29-31) — a rare edge case not
    worth the added complexity for how it's used (a heads-up nudge, not a hard number).
    """
    payday = await detect_payday(session, user_id)
    if payday is None:
        return None

    rows = await net_chi_rows(session, user_id)
    all_months = {tx_date.strftime("%Y-%m") for tx_date, _ in rows}
    all_months.discard(exclude_period)
    months_used = sorted(all_months)[-max_months:]
    if len(months_used) < MIN_MONTHS_FOR_PATTERN:
        return None
    month_set = set(months_used)

    window_end_day = min(payday + PAYDAY_SPIKE_WINDOW_DAYS, 31)
    window_days = window_end_day - payday + 1
    rest_days = max(31 - window_days, 1)

    window_total, rest_total = 0, 0
    for tx_date, net_amount in rows:
        if tx_date.strftime("%Y-%m") not in month_set:
            continue
        if payday <= tx_date.day <= window_end_day:
            window_total += net_amount
        else:
            rest_total += net_amount

    n = len(months_used)
    window_avg_per_day = window_total / n / window_days
    rest_avg_per_day = rest_total / n / rest_days
    if rest_avg_per_day <= 0:
        return None

    pct_above = round((window_avg_per_day - rest_avg_per_day) / rest_avg_per_day * 100)
    if pct_above < PAYDAY_SPIKE_THRESHOLD_PCT:
        return None

    return {
        "payday": payday,
        "window_end_day": window_end_day,
        "months_used": months_used,
        "window_avg_per_day": round(window_avg_per_day),
        "baseline_avg_per_day": round(rest_avg_per_day),
        "pct_above_baseline": pct_above,
    }


async def detect_small_purchase_streak(
    session: AsyncSession, user_id: int, today: date | None = None
) -> dict | None:
    """Flags a burst of several small chi transactions in a short trailing window — a
    common impulse/emotional-spending signature (many small buys in quick succession,
    rather than one deliberate large one). A plain count/threshold check over real
    transactions, no model involved."""
    today = today or date.today()
    window_start = today - timedelta(days=SMALL_PURCHASE_STREAK_WINDOW_DAYS - 1)
    rows = await net_chi_rows(session, user_id, start=window_start, end=today)
    small_amounts = [net_amount for _, net_amount in rows if net_amount <= SMALL_PURCHASE_MAX_AMOUNT]
    if len(small_amounts) < SMALL_PURCHASE_STREAK_MIN_COUNT:
        return None

    return {
        "count": len(small_amounts),
        "total_amount": sum(small_amounts),
        "window_start": window_start,
        "window_end": today,
    }
