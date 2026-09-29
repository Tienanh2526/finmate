"""Calendar-triggered spending-pattern nudge — unlike src/services/notifications.py
(which fires from a write, e.g. a new transaction), this has nothing to write-trigger
off of: "you're approaching your usual overspend window" is a fact about the calendar
date, not about any single action, so it needs a live background check instead. See
src/services/scheduler.py for what drives this on an interval.
"""

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import Notification, NotificationSeverity, NotificationType
from src.services.analytics import (
    PAYDAY_SPIKE_WINDOW_DAYS,
    SMALL_PURCHASE_MAX_AMOUNT,
    SMALL_PURCHASE_STREAK_WINDOW_DAYS,
    detect_overspend_pattern,
    detect_payday_spending_spike,
    detect_small_purchase_streak,
)

# How many days ahead of the flagged window to warn the user, so they can act before
# they're already in it rather than after.
LEAD_DAYS = 2

# The small-purchase streak looks at a trailing few-day window rather than a calendar
# month, so its notification dedupe window is days, not "once per month" like the
# other two patterns — otherwise a fresh streak next week would go unreported.
PURCHASE_STREAK_DEDUPE_DAYS = 3


async def check_and_notify_spending_pattern(session: AsyncSession, user_id: int, today: date | None = None) -> None:
    """Idempotent per (user, month): only ever raises one notification per user per
    calendar month, no matter how many times this is called during that month."""
    today = today or date.today()
    current_period = today.strftime("%Y-%m")

    pattern = await detect_overspend_pattern(session, user_id, exclude_period=current_period)
    if pattern is None:
        return

    bucket_start_day = pattern["bucket"] * 7 + 1
    days_until_window = bucket_start_day - today.day
    if not (0 <= days_until_window <= LEAD_DAYS):
        return

    month_start = datetime(today.year, today.month, 1)
    already_notified = await session.scalar(
        select(Notification).where(
            Notification.user_id == user_id,
            Notification.type == NotificationType.spending_pattern_alert,
            Notification.created_at >= month_start,
        )
    )
    if already_notified is not None:
        return

    session.add(
        Notification(
            user_id=user_id,
            type=NotificationType.spending_pattern_alert,
            title="Sắp đến giai đoạn bạn thường chi tiêu nhiều",
            body=(
                f"Trong {len(pattern['months_used'])} tháng gần đây, bạn thường chi tiêu nhiều hơn khoảng "
                f"{pattern['pct_above_baseline']}% vào khoảng ngày {pattern['day_range']} hàng tháng "
                f"(trung bình {pattern['avg_amount']:,}đ giai đoạn này). Hãy chú ý ngân sách nhé."
            ),
            severity=NotificationSeverity.info,
            ref_type="spending_pattern",
            ref_id=None,
        )
    )
    await session.commit()


async def check_and_notify_payday_spike(session: AsyncSession, user_id: int, today: date | None = None) -> None:
    """Idempotent per (user, month), same convention as check_and_notify_spending_pattern.
    Warns the user in the lead-up to their own detected payday that they tend to spend
    notably more right after getting paid — the "vung tay ngay vua nhan luong" pattern
    a generic budget-percentage alert wouldn't catch."""
    today = today or date.today()
    current_period = today.strftime("%Y-%m")

    pattern = await detect_payday_spending_spike(session, user_id, exclude_period=current_period)
    if pattern is None:
        return

    days_until_payday = pattern["payday"] - today.day
    if not (0 <= days_until_payday <= LEAD_DAYS):
        return

    month_start = datetime(today.year, today.month, 1)
    already_notified = await session.scalar(
        select(Notification).where(
            Notification.user_id == user_id,
            Notification.type == NotificationType.payday_spending_spike,
            Notification.created_at >= month_start,
        )
    )
    if already_notified is not None:
        return

    session.add(
        Notification(
            user_id=user_id,
            type=NotificationType.payday_spending_spike,
            title="Sắp đến ngày lương — dễ chi tiêu mạnh tay",
            body=(
                f"Bạn thường nhận tiền vào khoảng ngày {pattern['payday']} hàng tháng, và trong "
                f"{PAYDAY_SPIKE_WINDOW_DAYS} ngày sau đó thường chi tiêu nhiều hơn khoảng "
                f"{pattern['pct_above_baseline']}% so với ngày thường (trung bình "
                f"{pattern['window_avg_per_day']:,}đ/ngày so với {pattern['baseline_avg_per_day']:,}đ/ngày). "
                "Cân nhắc lên kế hoạch trước khi tiền về nhé."
            ),
            severity=NotificationSeverity.info,
            ref_type="payday_spending_spike",
            ref_id=None,
        )
    )
    await session.commit()


async def check_and_notify_purchase_streak(session: AsyncSession, user_id: int, today: date | None = None) -> None:
    """Dedupe window is days (PURCHASE_STREAK_DEDUPE_DAYS), not "once per month" like
    the other two checks — a streak is a short-lived trailing-window signal, so a fresh
    one next week should still get reported instead of being silenced for the rest of
    the month."""
    today = today or date.today()

    streak = await detect_small_purchase_streak(session, user_id, today=today)
    if streak is None:
        return

    dedupe_since = datetime.combine(today - timedelta(days=PURCHASE_STREAK_DEDUPE_DAYS), datetime.min.time())
    already_notified = await session.scalar(
        select(Notification).where(
            Notification.user_id == user_id,
            Notification.type == NotificationType.small_purchase_streak,
            Notification.created_at >= dedupe_since,
        )
    )
    if already_notified is not None:
        return

    session.add(
        Notification(
            user_id=user_id,
            type=NotificationType.small_purchase_streak,
            title="Nhiều giao dịch nhỏ liên tiếp",
            body=(
                f"Bạn vừa có {streak['count']} giao dịch nhỏ (dưới {SMALL_PURCHASE_MAX_AMOUNT:,}đ mỗi lần) "
                f"trong {SMALL_PURCHASE_STREAK_WINDOW_DAYS} ngày qua, tổng cộng {streak['total_amount']:,}đ. "
                "Đôi khi đây là dấu hiệu mua sắm theo cảm xúc — thử xem lại có khoản nào không thực sự cần không."
            ),
            severity=NotificationSeverity.info,
            ref_type="small_purchase_streak",
            ref_id=None,
        )
    )
    await session.commit()
