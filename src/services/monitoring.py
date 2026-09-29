"""Admin-facing system/user monitoring: real user-growth and feature-usage
stats computed from actual DB rows, plus a clearly-marked mock revenue view —
the app has no real subscription/billing system yet (see frontend/app/user/usage,
"chưa thu phí"), so there is no real revenue/subscription data to report. The
mock revenue is attached to real User rows (not just an invented aggregate
count): whether a given real user is a "subscriber", which plan, and when they
"started paying" are all deterministically seeded from that user's own id/
created_at, never random-per-request, so admins don't see the numbers — or
which accounts they're attached to — change on every refresh.

"Active" has no dedicated login-tracking column on User, so it's derived from
real activity: a user counts as active on a day if they created a transaction
or sent a chat message that day.

All "today"/day-bucket math here uses UTC, not local time: every `created_at`
column is stamped by the DB via `func.now()` (naive UTC), so bucketing by a
locally-computed `date.today()` would misfile the last several hours of each
local day into the wrong bucket — exactly the same class of bug already
present in /admin/stats's cost_today_usd. New code, so it's done right here.
"""

import hashlib
from bisect import bisect_right
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import (
    BankAccount,
    Budget,
    Category,
    ChatMessage,
    ChatRole,
    Goal,
    OverallBudget,
    Transaction,
    TxSource,
    User,
)
from src.models.schemas import (
    FeatureUsageItem,
    FeatureUsageOut,
    RevenueMockOut,
    RevenuePeriodPoint,
    RevenuePlanBreakdown,
    RevenueSubscriberOut,
    UserMetricsOut,
    UserMetricsPoint,
)


async def _active_user_ids_since(db: AsyncSession, since: datetime | None) -> set[int]:
    tx_stmt = select(Transaction.user_id.distinct())
    chat_stmt = select(ChatMessage.user_id.distinct()).where(ChatMessage.role == ChatRole.user)
    if since is not None:
        tx_stmt = tx_stmt.where(Transaction.created_at >= since)
        chat_stmt = chat_stmt.where(ChatMessage.created_at >= since)
    tx_ids = set((await db.scalars(tx_stmt)).all())
    chat_ids = set((await db.scalars(chat_stmt)).all())
    return tx_ids | chat_ids


def _as_date(value: date | str) -> date:
    """`func.date(...)` comes back as a native `date` on some drivers and an ISO
    string on others — normalize before using it in date arithmetic/bisect."""
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def _bucket_ranges(today: date, granularity: Literal["day", "week", "month"], periods: int) -> list[tuple[date, date]]:
    """`periods` contiguous (start_inclusive, end_exclusive) buckets, oldest first,
    the most recent one ending the day after `today`. Month buckets are calendar
    months (so admins read "Tháng 8" the way they'd expect); day/week buckets are
    fixed-size windows ending today, since there's no natural calendar anchor for those."""
    if granularity == "day":
        start = today - timedelta(days=periods - 1)
        return [(start + timedelta(days=i), start + timedelta(days=i + 1)) for i in range(periods)]
    if granularity == "week":
        end = today + timedelta(days=1)
        ranges = []
        for _ in range(periods):
            start = end - timedelta(days=7)
            ranges.append((start, end))
            end = start
        ranges.reverse()
        return ranges
    # month: walk back `periods` calendar months from the current one
    ranges = []
    year, month = today.year, today.month
    for _ in range(periods):
        start = date(year, month, 1)
        end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
        ranges.append((start, end))
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    ranges.reverse()
    return ranges


def _bucket_index(d: date, bucket_starts: list[date]) -> int | None:
    idx = bisect_right(bucket_starts, d) - 1
    return idx if idx >= 0 else None


async def get_user_metrics(
    db: AsyncSession, granularity: Literal["day", "week", "month"] = "day", periods: int = 30
) -> UserMetricsOut:
    today = datetime.utcnow().date()
    bucket_ranges = _bucket_ranges(today, granularity, periods)
    bucket_starts = [start for start, _ in bucket_ranges]
    start_dt = datetime.combine(bucket_ranges[0][0], time.min)
    end_dt = datetime.combine(bucket_ranges[-1][1], time.min)

    new_rows = (
        await db.execute(
            select(func.date(User.created_at), func.count(User.id))
            .where(User.created_at >= start_dt, User.created_at < end_dt)
            .group_by(func.date(User.created_at))
        )
    ).all()
    new_by_bucket: dict[int, int] = defaultdict(int)
    for d, c in new_rows:
        idx = _bucket_index(_as_date(d), bucket_starts)
        if idx is not None:
            new_by_bucket[idx] += c

    tx_rows = (
        await db.execute(
            select(Transaction.user_id, func.date(Transaction.created_at)).where(
                Transaction.created_at >= start_dt, Transaction.created_at < end_dt
            )
        )
    ).all()
    chat_rows = (
        await db.execute(
            select(ChatMessage.user_id, func.date(ChatMessage.created_at)).where(
                ChatMessage.created_at >= start_dt,
                ChatMessage.created_at < end_dt,
                ChatMessage.role == ChatRole.user,
            )
        )
    ).all()
    # Sets (not counts) per bucket so a user active on several days within the same
    # week/month bucket is still counted once — summing daily active counts would
    # overcount anyone who returns more than once in the period.
    active_by_bucket: dict[int, set[int]] = defaultdict(set)
    for uid, d in tx_rows:
        idx = _bucket_index(_as_date(d), bucket_starts)
        if idx is not None:
            active_by_bucket[idx].add(uid)
    for uid, d in chat_rows:
        idx = _bucket_index(_as_date(d), bucket_starts)
        if idx is not None:
            active_by_bucket[idx].add(uid)

    daily = [
        UserMetricsPoint(
            day=bucket_starts[i].isoformat(),
            new_users=new_by_bucket.get(i, 0),
            active_users=len(active_by_bucket.get(i, set())),
        )
        for i in range(len(bucket_ranges))
    ]

    total_users = await db.scalar(select(func.count(User.id))) or 0
    active_7 = await _active_user_ids_since(db, datetime.combine(today - timedelta(days=6), time.min))
    active_30 = await _active_user_ids_since(db, datetime.combine(today - timedelta(days=29), time.min))
    ever_active = await _active_user_ids_since(db, None)

    return UserMetricsOut(
        daily=daily,
        total_users=total_users,
        active_7d=len(active_7),
        active_30d=len(active_30),
        inactive_users=max(0, total_users - len(ever_active)),
    )


_TX_SOURCE_LABELS = {
    TxSource.manual: "Nhập tay",
    TxSource.csv_import: "Import CSV/Excel",
    TxSource.ocr: "OCR hóa đơn",
    TxSource.ai_agent: "AI tạo giao dịch",
    TxSource.sepay: "Đồng bộ ngân hàng (SePay)",
}


async def get_feature_usage(db: AsyncSession) -> FeatureUsageOut:
    tx_counts = (
        await db.execute(select(Transaction.source, func.count(Transaction.id)).group_by(Transaction.source))
    ).all()
    tx_by_source = dict(tx_counts)

    chat_count = await db.scalar(select(func.count(ChatMessage.id)).where(ChatMessage.role == ChatRole.user)) or 0
    goal_count = await db.scalar(select(func.count(Goal.id))) or 0
    budget_count = (await db.scalar(select(func.count(Budget.id))) or 0) + (
        await db.scalar(select(func.count(OverallBudget.id))) or 0
    )
    custom_category_count = await db.scalar(
        select(func.count(Category.id)).where(Category.user_id.is_not(None))
    ) or 0
    bank_link_count = await db.scalar(select(func.count(BankAccount.id))) or 0

    items = [
        FeatureUsageItem(feature=label, count=tx_by_source.get(src, 0)) for src, label in _TX_SOURCE_LABELS.items()
    ] + [
        FeatureUsageItem(feature="Chat với AI", count=chat_count),
        FeatureUsageItem(feature="Đặt ngân sách", count=budget_count),
        FeatureUsageItem(feature="Tạo mục tiêu tiết kiệm", count=goal_count),
        FeatureUsageItem(feature="Danh mục tuỳ chỉnh", count=custom_category_count),
        FeatureUsageItem(feature="Liên kết tài khoản ngân hàng", count=bank_link_count),
    ]
    items.sort(key=lambda item: item.count, reverse=True)
    return FeatureUsageOut(items=items)


# (name, monthly price VND, cumulative share threshold) — invented figures for
# demo purposes only; the app has no real pricing yet. A subscribed user lands
# on the first plan whose cumulative threshold their seeded plan-pick falls under.
_MOCK_PLANS = [
    ("Cơ bản", 39_000, 0.65),
    ("Plus", 89_000, 0.90),
    ("Pro", 199_000, 1.00),
]

# ~12% of users assumed paying — a plausible freemium conversion rate, not a
# real measured number (there's no billing system to measure from yet).
_MOCK_CONVERSION_RATE = 0.12


def _seeded_fraction(key: str) -> float:
    """Deterministic pseudo-random in [0, 1) from a string key — stable across
    requests (no flicker on refresh), unlike random.random()."""
    digest = hashlib.sha256(key.encode()).hexdigest()
    return int(digest[:8], 16) / 0xFFFFFFFF


def _mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    local, domain = email.split("@", 1)
    return f"{local[:2]}***@{domain}"


def _mock_subscription_start(user: User) -> date:
    """Deterministic "started paying" date: 1-45 days after the user's real
    signup — a plausible trial-to-paid delay, not a real payment timestamp."""
    offset_days = int(_seeded_fraction(f"vunli-sub-start-{user.id}") * 45) + 1
    return user.created_at.date() + timedelta(days=offset_days)


async def get_mock_revenue(db: AsyncSession) -> RevenueMockOut:
    """Picks real users as mock subscribers (deterministically, by user.id) rather
    than inventing a bare count — so admins can see exactly which real accounts
    the mock revenue is attached to, not just an unverifiable aggregate number."""
    users = (await db.scalars(select(User).order_by(User.id))).all()

    subscribers: list[tuple[User, str, int]] = []
    for user in users:
        if _seeded_fraction(f"vunli-sub-pick-{user.id}") >= _MOCK_CONVERSION_RATE:
            continue
        plan_pick = _seeded_fraction(f"vunli-sub-plan-{user.id}")
        for name, price, cum_share in _MOCK_PLANS:
            if plan_pick <= cum_share:
                subscribers.append((user, name, price))
                break

    total_revenue = sum(price for _, _, price in subscribers)

    plan_totals = {name: [0, price] for name, price, _ in _MOCK_PLANS}
    for _, plan_name, _price in subscribers:
        plan_totals[plan_name][0] += 1
    by_plan = [
        RevenuePlanBreakdown(plan=name, subscribers=count, price=price, revenue=count * price)
        for name, (count, price) in plan_totals.items()
    ]

    today = datetime.utcnow().date()
    by_period: list[RevenuePeriodPoint] = []
    for i in range(5, -1, -1):
        month_index = today.month - 1 - i
        year = today.year + month_index // 12
        month = month_index % 12 + 1
        active = [
            (user, price) for user, _plan_name, price in subscribers
            if (_mock_subscription_start(user).year, _mock_subscription_start(user).month) <= (year, month)
        ]
        by_period.append(
            RevenuePeriodPoint(
                period=f"{year}-{month:02d}",
                subscriptions=len(active),
                revenue=sum(price for _, price in active),
            )
        )

    return RevenueMockOut(
        total_revenue=total_revenue,
        total_subscriptions=len(subscribers),
        by_plan=by_plan,
        by_period=by_period,
        subscribers=[
            RevenueSubscriberOut(
                user_id=user.id,
                full_name=user.full_name,
                email_masked=_mask_email(user.email),
                plan=plan_name,
                price=price,
                subscribed_since=_mock_subscription_start(user).isoformat(),
            )
            for user, plan_name, price in subscribers
        ],
    )
