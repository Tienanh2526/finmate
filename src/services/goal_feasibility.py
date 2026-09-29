"""Checks whether a new/edited savings goal is realistic — two independent signals,
both advisory (never blocks creation; the caller always still creates/proposes the
goal and just surfaces the warning for the user to confirm or adjust). See
src/services/wallet.py's get_goal_committed_amount for why "committed" means the
REMAINING (target - saved) amount, not saved_amount itself."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from src.services.analytics import recent_monthly_averages
from src.services.wallet import get_goal_committed_amount, get_wallet_balance

# A goal within this margin of "just barely" realistic isn't worth warning about —
# only flag when the required pace clearly exceeds what the user's real average
# income/expense history supports.
_PACE_TOLERANCE = 1.0


def _months_between(today: date, deadline: date) -> int:
    """Calendar-month difference, floored at 1 — same convention as frontend/lib/
    analytics.ts's monthsBetween (a deadline later this same month still counts as
    "1 month left", not 0, so a monthly pace is always computable)."""
    months = (deadline.year - today.year) * 12 + (deadline.month - today.month)
    return max(1, months)


@dataclass(frozen=True)
class FeasibilityResult:
    months_left: int
    required_monthly_pace: int
    realistic_monthly_pace: int | None  # None when there's not enough transaction history to judge
    feasible_by_pace: bool
    wallet_balance: int
    total_committed_if_created: int  # every other goal's remaining + this goal's own remaining
    feasible_by_balance: bool

    @property
    def feasible(self) -> bool:
        return self.feasible_by_pace and self.feasible_by_balance


async def check_goal_feasibility(
    db: AsyncSession, user_id: int, target_amount: int, saved_amount: int, deadline: date | None,
    exclude_goal_id: int | None = None,
) -> FeasibilityResult | None:
    """None when there's no deadline — same "no deadline = no time-bound commitment to
    judge" rule used everywhere else a goal's pace matters (see get_goal_committed_amount,
    frontend's cashFlow.goalTarget)."""
    if deadline is None:
        return None

    remaining = max(0, target_amount - saved_amount)
    months_left = _months_between(date.today(), deadline)
    required_pace = -(-remaining // months_left)  # ceil division

    months_used, avg_income, avg_expense_by_category = await recent_monthly_averages(
        db, user_id, exclude_period=date.today().strftime("%Y-%m")
    )
    realistic_pace = (avg_income - sum(avg_expense_by_category.values())) if months_used else None
    # Not enough history to judge pace at all — don't guess a warning either way (same
    # discipline as every other "chưa đủ dữ liệu" tool in this app).
    feasible_by_pace = True if realistic_pace is None else required_pace <= realistic_pace * _PACE_TOLERANCE

    wallet_balance = await get_wallet_balance(db, user_id)
    other_committed = await get_goal_committed_amount(db, user_id, exclude_goal_id=exclude_goal_id)
    total_committed = other_committed + remaining
    feasible_by_balance = total_committed <= wallet_balance

    return FeasibilityResult(
        months_left=months_left,
        required_monthly_pace=required_pace,
        realistic_monthly_pace=realistic_pace,
        feasible_by_pace=feasible_by_pace,
        wallet_balance=wallet_balance,
        total_committed_if_created=total_committed,
        feasible_by_balance=feasible_by_balance,
    )


def build_feasibility_warning(result: FeasibilityResult | None) -> str | None:
    """Human-readable Vietnamese warning for the 2 independent feasibility signals —
    shared by propose_create_goal (AI chat) and POST /goals (manual form) so the exact
    same reasoning text appears in both. None when the goal is feasible (or has no
    deadline, i.e. result is None) — nothing to warn about."""
    if result is None or result.feasible:
        return None
    reasons = []
    if not result.feasible_by_pace and result.realistic_monthly_pace is not None:
        reasons.append(
            f"cần để dành khoảng {result.required_monthly_pace:,}đ/tháng trong {result.months_left} tháng "
            f"tới để kịp hạn, nhưng nhịp để dành trung bình thật gần đây chỉ khoảng "
            f"{result.realistic_monthly_pace:,}đ/tháng"
        )
    if not result.feasible_by_balance:
        reasons.append(
            f"tổng các mục tiêu đang cam kết (kể cả mục tiêu này) là {result.total_committed_if_created:,}đ, "
            f"vượt quá số dư ví hiện có ({result.wallet_balance:,}đ)"
        )
    return "; ".join(reasons)
