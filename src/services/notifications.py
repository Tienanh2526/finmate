"""Write-triggered proactive nudges: after a transaction or goal contribution is
written, check whether it just pushed a budget or goal across a threshold, and
if so create a Notification. No scheduler — this only ever fires from a write.

Dedup strategy: compare the current tier against the tier of the *last*
notification already raised for this exact budget/goal. Only insert a new row
when the tier actually changed, so re-saving within the same tier doesn't spam.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import (
    Budget,
    Category,
    Goal,
    Notification,
    NotificationSeverity,
    NotificationType,
    OverallBudget,
)
from src.services.analytics import category_spent_range
from src.services.period import period_bounds

_TIER_TYPE = {
    "warning": NotificationType.budget_warning,
    "exceeded": NotificationType.budget_exceeded,
    "milestone": NotificationType.goal_milestone,
    "completed": NotificationType.goal_completed,
}


def _budget_tier(pct: float) -> str | None:
    if pct >= 100:
        return "exceeded"
    if pct >= 90:
        return "warning"
    return None


def _goal_tier(pct: float) -> str | None:
    if pct >= 100:
        return "completed"
    if pct >= 50:
        return "milestone"
    return None


async def _last_tier(db: AsyncSession, user_id: int, ref_type: str, ref_id: int) -> str | None:
    last = await db.scalar(
        select(Notification)
        .where(Notification.user_id == user_id, Notification.ref_type == ref_type, Notification.ref_id == ref_id)
        .order_by(Notification.created_at.desc())
        .limit(1)
    )
    if last is None:
        return None
    for tier, ntype in _TIER_TYPE.items():
        if last.type == ntype:
            return tier
    return None


async def evaluate_budget_notification(db: AsyncSession, user_id: int, category_id: int | None, period: str) -> None:
    if category_id is None:
        return
    budget = await db.scalar(
        select(Budget).where(Budget.user_id == user_id, Budget.category_id == category_id, Budget.period == period)
    )
    if budget is None or budget.limit_amount <= 0:
        return

    start, end = period_bounds(period)
    spent = await category_spent_range(db, user_id, category_id, start, end)
    pct = round((spent / budget.limit_amount) * 100)
    tier = _budget_tier(pct)
    if tier is None:
        return

    if await _last_tier(db, user_id, "budget", budget.id) == tier:
        return

    category = await db.get(Category, category_id)
    category_name = category.name if category else "danh mục"
    db.add(
        Notification(
            user_id=user_id,
            type=_TIER_TYPE[tier],
            title=f"Ngân sách {category_name} {'đã vượt hạn mức' if tier == 'exceeded' else 'sắp vượt hạn mức'}",
            body=f"Đã chi {spent:,}đ / {budget.limit_amount:,}đ ({pct}%) cho {category_name} tháng {period}.",
            severity=NotificationSeverity.danger if tier == "exceeded" else NotificationSeverity.warning,
            ref_type="budget",
            ref_id=budget.id,
        )
    )
    await db.commit()


async def evaluate_overall_budget_notification(db: AsyncSession, user_id: int, period: str) -> None:
    overall = await db.scalar(
        select(OverallBudget).where(OverallBudget.user_id == user_id, OverallBudget.period == period)
    )
    if overall is None or overall.limit_amount <= 0:
        return

    start, end = period_bounds(period)
    spent = await category_spent_range(db, user_id, None, start, end)
    pct = round((spent / overall.limit_amount) * 100)
    tier = _budget_tier(pct)
    if tier is None:
        return

    if await _last_tier(db, user_id, "overall_budget", overall.id) == tier:
        return

    db.add(
        Notification(
            user_id=user_id,
            type=_TIER_TYPE[tier],
            title=f"Ngân sách tổng {'đã vượt hạn mức' if tier == 'exceeded' else 'sắp vượt hạn mức'}",
            body=f"Đã chi {spent:,}đ / {overall.limit_amount:,}đ ({pct}%) tổng chi tiêu tháng {period}.",
            severity=NotificationSeverity.danger if tier == "exceeded" else NotificationSeverity.warning,
            ref_type="overall_budget",
            ref_id=overall.id,
        )
    )
    await db.commit()


async def evaluate_goal_notification(db: AsyncSession, user_id: int, goal_id: int) -> None:
    goal = await db.get(Goal, goal_id)
    if goal is None or goal.target_amount <= 0:
        return

    pct = round((goal.saved_amount / goal.target_amount) * 100)
    tier = _goal_tier(pct)
    if tier is None:
        return

    if await _last_tier(db, user_id, "goal", goal.id) == tier:
        return

    db.add(
        Notification(
            user_id=user_id,
            type=_TIER_TYPE[tier],
            title=f"Mục tiêu {goal.name} {'đã hoàn thành' if tier == 'completed' else 'đạt cột mốc'}",
            body=(
                f"Bạn đã tiết kiệm {goal.saved_amount:,}đ / {goal.target_amount:,}đ ({pct}%) cho {goal.name}."
                if tier == "milestone"
                else f"Chúc mừng! Bạn đã đạt mục tiêu {goal.name} ({goal.target_amount:,}đ)."
            ),
            severity=NotificationSeverity.info,
            ref_type="goal",
            ref_id=goal.id,
        )
    )
    await db.commit()
