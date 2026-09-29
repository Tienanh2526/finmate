"""Reusable demo-data seed/reset logic, shared by scripts/seed_db.py and the
admin API (POST /admin/demo-data/seed and /reset)."""

import calendar
import random
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import (
    AgentLog,
    BankAccount,
    BankProvider,
    Budget,
    Category,
    ChatMessage,
    ChatSession,
    Goal,
    Role,
    Subscription,
    SubscriptionTier,
    Transaction,
    TxSource,
    TxStatus,
    TxType,
    User,
)
from src.services.auth import hash_password
from src.services.bank_sync import hash_account_number, mask_account_number

# Matches the fixture payload documented for local SePay webhook testing
# (see docs/... and README section on simulating a SePay webhook): a webhook with
# bank_account_xid="bank_demo_001" or account_number="0123456789" routes to the
# demo user via this seeded link, without needing a real SePay account for local dev.
DEMO_SEPAY_BANK_ACCOUNT_XID = "bank_demo_001"
DEMO_SEPAY_ACCOUNT_NUMBER = "0123456789"

DEMO_USER_EMAIL = "user@finmate.vn"
DEMO_ADMIN_EMAIL = "admin@finmate.vn"


DEFAULT_CATEGORIES = [
    {"name": "Ăn uống", "icon": "🍜", "color": "#f59e0b", "type": TxType.chi},
    {"name": "Di chuyển", "icon": "🚗", "color": "#3b82f6", "type": TxType.chi},
    {"name": "Mua sắm", "icon": "🛍️", "color": "#8b5cf6", "type": TxType.chi},
    {"name": "Hóa đơn", "icon": "💡", "color": "#06b6d4", "type": TxType.chi},
    {"name": "Giải trí", "icon": "🎮", "color": "#f43f5e", "type": TxType.chi},
    {"name": "Sức khỏe", "icon": "🏥", "color": "#10b981", "type": TxType.chi},
    {"name": "Khác", "icon": "📦", "color": "#94a3b8", "type": TxType.chi},
    {"name": "Lương", "icon": "💰", "color": "#10b981", "type": TxType.thu},
    {"name": "Thưởng", "icon": "🎁", "color": "#f59e0b", "type": TxType.thu},
]

def _demo_transactions(today: date) -> list[dict]:
    """Anchored to `today` (not a fixed calendar date) so the demo account's newest
    transaction always lands in the current month — a hardcoded date here previously
    drifted stale over time and silently desynced from DEMO_BUDGETS' period, which
    made the dashboard's budget-health widget show "—" for anyone running the seed
    long after the original fixture date."""
    return [
        {"date": today, "desc": "Lương tháng này", "type": TxType.thu, "cat": "Lương", "amount": 15_000_000},
        {"date": today, "desc": "Grab đi làm", "type": TxType.chi, "cat": "Di chuyển", "amount": -85_000},
        {"date": today - timedelta(days=1), "desc": "Bún bò Huế", "type": TxType.chi, "cat": "Ăn uống", "amount": -65_000},
        {"date": today - timedelta(days=1), "desc": "Shopee mua sắm", "type": TxType.chi, "cat": "Mua sắm", "amount": -450_000},
        {"date": today - timedelta(days=2), "desc": "Tiền điện", "type": TxType.chi, "cat": "Hóa đơn", "amount": -320_000},
        {"date": today - timedelta(days=3), "desc": "Netflix", "type": TxType.chi, "cat": "Giải trí", "amount": -179_000},
        {"date": today - timedelta(days=4), "desc": "Cà phê Highlands", "type": TxType.chi, "cat": "Ăn uống", "amount": -75_000},
        {"date": today - timedelta(days=5), "desc": "Thưởng dự án", "type": TxType.thu, "cat": "Thưởng", "amount": 2_000_000},
        {"date": today - timedelta(days=6), "desc": "Grab Food gọi đồ", "type": TxType.chi, "cat": "Ăn uống", "amount": -120_000},
        {
            "date": today - timedelta(days=7),
            "desc": "Momo chuyển khoản",
            "type": TxType.chi,
            "cat": "Khác",
            "amount": -500_000,
            "status": TxStatus.cho_xu_ly,
        },
    ]


DEMO_BUDGETS = [
    {"cat": "Ăn uống", "limit_amount": 2_000_000},
    {"cat": "Di chuyển", "limit_amount": 1_000_000},
    {"cat": "Giải trí", "limit_amount": 500_000},
    {"cat": "Mua sắm", "limit_amount": 1_500_000},
    {"cat": "Hóa đơn", "limit_amount": 800_000},
    {"cat": "Sức khỏe", "limit_amount": 500_000},
    {"cat": "Khác", "limit_amount": 600_000},
]


def _demo_goals(today: date) -> list[dict]:
    """Deadlines anchored to `today` for the same reason as _demo_transactions — a
    fixed past deadline would silently read as "overdue" once enough real time passed.
    Sized so their combined remaining amount (target - saved) stays comfortably below
    a typical demo_user wallet balance — the previous 8M/4.5M/20M remaining totalled
    32.5M against a balance that starts well under that, which made "available balance"
    (wallet balance minus unfunded goal commitments) render negative on the wallet page."""
    return [
        {"name": "Mua laptop", "icon": "💻", "target_amount": 20_000_000, "saved_amount": 14_000_000, "deadline": today + timedelta(days=120)},
        {"name": "Du lịch Đà Nẵng", "icon": "✈️", "target_amount": 8_000_000, "saved_amount": 5_000_000, "deadline": today + timedelta(days=270)},
        {"name": "Quỹ khẩn cấp", "icon": "🛡️", "target_amount": 25_000_000, "saved_amount": 17_000_000, "deadline": today + timedelta(days=470)},
    ]


# ---- Additional mock users with generated transaction history ----
# Deterministic (seeded RNG per user) so re-running against a fresh DB always produces
# the same data — useful for demos/screenshots that need to look the same every time.

MOCK_USERS = [
    {"email": "bich@finmate.vn", "name": "Trần Thị Bích", "password": "demo123", "monthly_income": 10_000_000, "seed": 1, "tier": SubscriptionTier.free},
    {"email": "hung@finmate.vn", "name": "Lê Văn Hùng", "password": "demo123", "monthly_income": 18_000_000, "seed": 2, "tier": SubscriptionTier.plus},
    {"email": "lan@finmate.vn", "name": "Phạm Thị Lan", "password": "demo123", "monthly_income": 25_000_000, "seed": 3, "tier": SubscriptionTier.pro},
    {"email": "quan@finmate.vn", "name": "Đỗ Minh Quân", "password": "demo123", "monthly_income": 15_000_000, "seed": 4, "tier": SubscriptionTier.free},
]

# Far enough out that a demo/manually-granted paid subscription never "expires" on
# its own mid-demo — there's no renewal flow yet (no payment gateway), so this just
# needs to comfortably outlive any reasonable demo/grading window.
_MOCK_SUBSCRIPTION_PERIOD_END = date.today() + timedelta(days=3650)


async def _ensure_subscription(session: AsyncSession, user: User, tier: SubscriptionTier, force: bool = False) -> None:
    """By default idempotent — creates the row if missing, otherwise leaves an
    existing one alone (so re-running the seed never resets a MOCK_USERS persona's
    tier an admin changed by hand via PUT /admin/users/{id}/subscription).

    `force=True` always (re-)sets the tier even if a row already exists — needed for
    the flagship demo_user/demo_admin accounts specifically: the subscriptions table's
    own migration backfills every existing user to `free` (it has to pick something),
    which would otherwise permanently stick since this function's default idempotent
    check would see that backfilled row and never touch it again on a later reseed."""
    existing = await session.scalar(select(Subscription).where(Subscription.user_id == user.id))
    period_end = None if tier == SubscriptionTier.free else _MOCK_SUBSCRIPTION_PERIOD_END
    if existing is not None:
        if force:
            existing.tier = tier
            existing.current_period_end = period_end
        return
    session.add(Subscription(user_id=user.id, tier=tier, current_period_end=period_end))

MOCK_MONTHS = 3
MOCK_TX_PER_MONTH = 20  # 1 salary + 19 expenses

# category -> % of monthly_income used as that category's budget limit for MOCK_USERS
# (demo_user keeps the fixed DEMO_BUDGETS amounts instead, unrelated to income).
# Mua sắm/Hóa đơn/Sức khỏe run a wider margin above their MOCK_EXPENSE_PROFILE expected
# value than the other categories, since a single unlucky high-amount random draw in a
# 19-expense month can otherwise blow well past a tightly-sized limit and read as broken
# on the budget-health widget rather than a normal month.
MOCK_BUDGET_PCT: dict[str, float] = {
    "Ăn uống": 0.15,
    "Di chuyển": 0.08,
    "Mua sắm": 0.24,
    "Hóa đơn": 0.08,
    "Giải trí": 0.06,
    "Sức khỏe": 0.05,
    "Khác": 0.10,
}


def _mock_budgets(monthly_income: int) -> list[dict]:
    return [{"cat": cat, "limit_amount": round(monthly_income * pct, -3)} for cat, pct in MOCK_BUDGET_PCT.items()]


def _mock_goals(monthly_income: int, today: date) -> list[dict]:
    """Deadlines anchored to `today` for the same reason as _demo_goals. Sized so the
    combined remaining amount across both goals (~1x monthly_income) stays comfortably
    under a typical accumulated wallet balance (net savings run well above 1x income
    after even a single MOCK_MONTHS seed) — the previous 3x/2x targets left ~3.2x income
    of unfunded commitment, which routinely priced out the wallet page's "available
    balance" (balance minus unfunded goal commitments) into negative territory."""
    return [
        {
            "name": "Quỹ khẩn cấp", "icon": "🛡️",
            "target_amount": round(monthly_income * 1.2, -4), "saved_amount": round(monthly_income * 0.6, -4),
            "deadline": today + timedelta(days=365),
        },
        {
            "name": "Mua sắm lớn", "icon": "🛍️",
            "target_amount": round(monthly_income * 0.8, -4), "saved_amount": round(monthly_income * 0.4, -4),
            "deadline": today + timedelta(days=200),
        },
    ]

# category -> (sample descriptions, (min_amount, max_amount), relative frequency weight)
MOCK_EXPENSE_PROFILE: dict[str, tuple[list[str], tuple[int, int], int]] = {
    "Ăn uống": (["Cơm trưa văn phòng", "Bún chả", "Trà sữa", "Cà phê sáng", "Ăn tối cùng bạn", "Gọi đồ Grab Food", "Phở sáng", "Buffet cuối tuần"], (30_000, 150_000), 30),
    "Di chuyển": (["Grab đi làm", "Đổ xăng", "Vé xe buýt", "Grab về nhà", "Gửi xe tháng"], (20_000, 100_000), 16),
    "Mua sắm": (["Shopee mua sắm", "Mua quần áo", "Tiki đặt hàng", "Mua đồ gia dụng"], (100_000, 500_000), 12),
    "Hóa đơn": (["Tiền điện", "Tiền nước", "Tiền internet", "Cước điện thoại"], (150_000, 400_000), 10),
    "Giải trí": (["Netflix", "Spotify", "Xem phim rạp", "Karaoke cùng bạn"], (50_000, 300_000), 10),
    "Sức khỏe": (["Mua thuốc", "Khám sức khỏe", "Phòng gym", "Mua vitamin"], (50_000, 300_000), 8),
    "Khác": (["Chuyển khoản bạn bè", "Quà sinh nhật", "Sửa xe", "Chi phí phát sinh"], (50_000, 400_000), 14),
}


def _recent_month_starts(n: int) -> list[date]:
    """The first-of-month date for each of the last n months, oldest first, including
    the current (in-progress) month."""
    today = date.today()
    year, month = today.year, today.month
    months = []
    for _ in range(n):
        months.append(date(year, month, 1))
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    return list(reversed(months))


def _generate_month_transactions(rng: random.Random, monthly_income: int, year: int, month: int, max_day: int) -> list[dict]:
    """MOCK_TX_PER_MONTH transactions (1 salary + rest expenses) for a single month.
    Split out from _generate_mock_transactions so a top-up seed can generate just the
    current month without re-touching months that already have rows in the DB."""
    categories = list(MOCK_EXPENSE_PROFILE.keys())
    weights = [MOCK_EXPENSE_PROFILE[c][2] for c in categories]

    salary_day = min(5, max_day)
    transactions = [
        {
            "date": date(year, month, salary_day),
            "desc": f"Lương tháng {month}",
            "type": TxType.thu,
            "cat": "Lương",
            "amount": monthly_income,
        }
    ]
    for _ in range(MOCK_TX_PER_MONTH - 1):
        category = rng.choices(categories, weights=weights, k=1)[0]
        descriptions, (lo, hi), _weight = MOCK_EXPENSE_PROFILE[category]
        day = rng.randint(1, max_day)
        amount = -round(rng.randint(lo, hi), -3)  # round to nearest 1,000đ
        transactions.append(
            {
                "date": date(year, month, day),
                "desc": rng.choice(descriptions),
                "type": TxType.chi,
                "cat": category,
                "amount": amount,
            }
        )
    return transactions


def _generate_mock_transactions(rng: random.Random, monthly_income: int) -> list[dict]:
    """Full initial history: MOCK_TX_PER_MONTH transactions per month, spread across
    MOCK_MONTHS recent months — never dated into the future for the current
    in-progress month. Used only the first time a mock user is seeded; later months
    are topped up one at a time by _generate_month_transactions (see _seed_mock_users)."""
    today = date.today()
    transactions = []
    for month_start in _recent_month_starts(MOCK_MONTHS):
        is_current_month = month_start.year == today.year and month_start.month == today.month
        if is_current_month:
            max_day = today.day
        else:
            # Always room for the salary date even very early in a month.
            max_day = max(calendar.monthrange(month_start.year, month_start.month)[1], 5)
        transactions += _generate_month_transactions(rng, monthly_income, month_start.year, month_start.month, max_day)
    return transactions


async def _ensure_period_budgets(
    session: AsyncSession, user_id: int, categories_by_name: dict, period: str, specs: list[dict]
) -> int:
    """Idempotent per (user, category, period) and called on every seed run — unlike
    Transactions/Goals, Budget rows are looked up by an exact period match, so a budget
    set seeded once under an old month would otherwise silently read as empty forever
    once the calendar rolls into a new month. Returns how many rows were newly created."""
    existing_category_ids = set(
        (
            await session.scalars(
                select(Budget.category_id).where(Budget.user_id == user_id, Budget.period == period)
            )
        ).all()
    )
    created = 0
    for spec in specs:
        category = categories_by_name[spec["cat"]]
        if category.id in existing_category_ids:
            continue
        session.add(Budget(user_id=user_id, category_id=category.id, period=period, limit_amount=spec["limit_amount"]))
        created += 1
    return created


async def _ensure_budgets_for_all_periods(
    session: AsyncSession, user_id: int, categories_by_name: dict, specs: list[dict], current_period: str
) -> int:
    """_ensure_period_budgets only backfills the current period — called alone, every
    earlier month a demo account has Transaction history for is left with zero Budget
    rows, so clicking into a past month on the Ngân sách page shows nothing even though
    that month has real spending. Backfill every period the user actually has
    transactions in (plus the current period, even before any transaction exists there
    yet) using the same limits every month — real budgets don't get re-planned monthly."""
    tx_dates = (await session.scalars(select(Transaction.tx_date).where(Transaction.user_id == user_id))).all()
    periods = {d.strftime("%Y-%m") for d in tx_dates} | {current_period}
    created = 0
    for period in sorted(periods):
        created += await _ensure_period_budgets(session, user_id, categories_by_name, period, specs)
    return created


async def _seed_mock_users(session: AsyncSession, categories_by_name: dict, today: date, current_period: str) -> dict:
    """Idempotent per user and per data kind: transactions are (re-)generated in full
    only for a mock user that doesn't have any yet; a user who already has history but
    is missing the current calendar month gets just that month topped up (so the
    calendar rolling into a new month doesn't leave transactions frozen in the past
    while budgets keep getting refreshed for a period nothing backs — see
    _ensure_period_budgets). Goals are one-shot: they don't need a monthly refresh."""
    newly_seeded = 0
    topped_up = 0
    transactions_created = 0
    budgets_created = 0
    goals_created = 0
    month_start = today.replace(day=1)
    for spec in MOCK_USERS:
        user = await session.scalar(select(User).where(User.email == spec["email"]))
        if user is None:
            user = User(
                full_name=spec["name"], email=spec["email"],
                password_hash=hash_password(spec["password"]), role=Role.user,
            )
            session.add(user)
            await session.flush()

        # force=True for the same reason as demo_user/demo_admin below — these 4
        # personas exist specifically to demonstrate a fixed free/plus/pro/free
        # distribution, which the subscriptions table's own backfill migration would
        # otherwise have permanently stuck at `free` for anyone who already existed
        # before that migration ran.
        await _ensure_subscription(session, user, spec["tier"], force=True)

        has_transactions = await session.scalar(select(Transaction).where(Transaction.user_id == user.id).limit(1))
        if has_transactions is None:
            rng = random.Random(spec["seed"])
            txs = _generate_mock_transactions(rng, spec["monthly_income"])
            newly_seeded += 1
        else:
            has_current_month = await session.scalar(
                select(Transaction).where(Transaction.user_id == user.id, Transaction.tx_date >= month_start).limit(1)
            )
            if has_current_month is None:
                # Seed keyed by (user, period) so it's deterministic yet distinct from
                # the initial-seed sequence — re-running the same month never regenerates it.
                rng = random.Random(f"{spec['seed']}:{current_period}")
                txs = _generate_month_transactions(rng, spec["monthly_income"], today.year, today.month, today.day)
                topped_up += 1
            else:
                txs = []
        for tx in txs:
            session.add(
                Transaction(
                    user_id=user.id,
                    category_id=categories_by_name[tx["cat"]].id,
                    tx_date=tx["date"],
                    description=tx["desc"],
                    type=tx["type"],
                    amount=tx["amount"],
                    source=TxSource.manual,
                )
            )
        transactions_created += len(txs)

        has_goals = await session.scalar(select(Goal).where(Goal.user_id == user.id).limit(1))
        if has_goals is None:
            for g in _mock_goals(spec["monthly_income"], today):
                session.add(
                    Goal(
                        user_id=user.id, name=g["name"], icon=g["icon"], target_amount=g["target_amount"],
                        saved_amount=g["saved_amount"], deadline=g["deadline"],
                    )
                )
            goals_created += 1

        budgets_created += await _ensure_budgets_for_all_periods(
            session, user.id, categories_by_name, _mock_budgets(spec["monthly_income"]), current_period
        )

    return {
        "mock_users_seeded": newly_seeded,
        "mock_users_topped_up": topped_up,
        "mock_transactions_created": transactions_created,
        "mock_budgets_created": budgets_created,
        "mock_goals_created": goals_created,
    }


async def seed_demo_data(session: AsyncSession) -> dict:
    """Idempotent and safe to call again after reset_demo_data() or in a later
    calendar month: users/categories/goals are seeded only if missing. Transactions
    and budgets are both refreshed per current month/period on every call (see
    _ensure_period_budgets and the has_current_month_tx checks below/in
    _seed_mock_users) so demo accounts never sit frozen in whatever month they were
    first seeded in — only the current month's data is (re-)generated; earlier
    months already in the DB are left untouched."""
    demo_user = await session.scalar(select(User).where(User.email == DEMO_USER_EMAIL))
    if demo_user is None:
        demo_user = User(full_name="Nguyễn Minh Anh", email=DEMO_USER_EMAIL, password_hash=hash_password("user123"), role=Role.user)
        session.add(demo_user)

    demo_admin = await session.scalar(select(User).where(User.email == DEMO_ADMIN_EMAIL))
    if demo_admin is None:
        demo_admin = User(full_name="Admin", email=DEMO_ADMIN_EMAIL, password_hash=hash_password("admin123"), role=Role.admin)
        session.add(demo_admin)

    await session.flush()

    # demo_user/demo_admin stay on whatever the subscriptions-table migration backfilled
    # (free) — only 2 demo accounts total are meant to be on a paid tier, and MOCK_USERS'
    # hung (plus) / lan (pro) below already cover that, so both tiers are still visible
    # without touching the two most-used login accounts.

    # Global-only: a personal category (some user's own) could coincidentally share a
    # name with a default one without meaning the default already exists.
    existing_cats = (await session.scalars(select(Category).where(Category.user_id.is_(None)))).all()
    categories_by_name = {c.name: c for c in existing_cats}
    for c in DEFAULT_CATEGORIES:
        if c["name"] in categories_by_name:
            continue
        category = Category(name=c["name"], icon=c["icon"], color=c["color"], type=c["type"], is_default=True)
        session.add(category)
        categories_by_name[c["name"]] = category
    await session.flush()

    today = date.today()
    current_period = today.strftime("%Y-%m")
    month_start = today.replace(day=1)

    # Gated per-month (not "has any transaction ever") so a demo user seeded in a
    # previous month gets that month's data topped up on the next seed call instead of
    # sitting frozen — the same staleness fix as _ensure_period_budgets/_seed_mock_users.
    has_current_month_tx = await session.scalar(
        select(Transaction).where(Transaction.user_id == demo_user.id, Transaction.tx_date >= month_start).limit(1)
    )
    demo_transactions = _demo_transactions(today) if has_current_month_tx is None else []
    for tx in demo_transactions:
        session.add(
            Transaction(
                user_id=demo_user.id,
                category_id=categories_by_name[tx["cat"]].id,
                tx_date=tx["date"],
                description=tx["desc"],
                type=tx["type"],
                amount=tx["amount"],
                status=tx.get("status", TxStatus.hoan_thanh),
                source=TxSource.manual,
            )
        )

    # Goals are one-shot (not re-created monthly) — their deadlines already stay far
    # enough in the future (see _demo_goals) and re-running seed shouldn't reset
    # progress an admin or the demo flow may have adjusted by hand.
    has_goals = await session.scalar(select(Goal).where(Goal.user_id == demo_user.id).limit(1))
    demo_goals = _demo_goals(today) if has_goals is None else []
    for g in demo_goals:
        session.add(
            Goal(
                user_id=demo_user.id, name=g["name"], icon=g["icon"], target_amount=g["target_amount"],
                saved_amount=g["saved_amount"], deadline=g["deadline"],
            )
        )

    has_bank_account = await session.scalar(
        select(BankAccount).where(BankAccount.user_id == demo_user.id).limit(1)
    )
    if has_bank_account is None:
        session.add(
            BankAccount(
                user_id=demo_user.id,
                provider=BankProvider.sepay,
                bank_name="MBBank",
                account_number_masked=mask_account_number(DEMO_SEPAY_ACCOUNT_NUMBER),
                account_number_hash=hash_account_number(DEMO_SEPAY_ACCOUNT_NUMBER),
                sepay_bank_account_id=DEMO_SEPAY_BANK_ACCOUNT_XID,
            )
        )

    demo_user_budgets_created = await _ensure_budgets_for_all_periods(
        session, demo_user.id, categories_by_name, DEMO_BUDGETS, current_period
    )

    await session.flush()
    mock_result = await _seed_mock_users(session, categories_by_name, today, current_period)

    await session.commit()
    any_new_data = bool(
        demo_transactions or demo_goals or demo_user_budgets_created
        or mock_result["mock_transactions_created"] or mock_result["mock_goals_created"] or mock_result["mock_budgets_created"]
    )
    return {
        "users": 2 + len(MOCK_USERS),
        "categories": len(categories_by_name),
        "transactions": len(demo_transactions),
        "budgets": demo_user_budgets_created + mock_result["mock_budgets_created"],
        "goals": len(demo_goals) + mock_result["mock_goals_created"],
        "already_seeded": not any_new_data,
        "mock_users_seeded": mock_result["mock_users_seeded"],
        "mock_transactions": mock_result["mock_transactions_created"],
    }


async def reset_demo_data(session: AsyncSession) -> dict:
    """Deletes demo business data while preserving the append-only audit trail.
    Users and categories are kept (needed for login and re-seeding)."""
    counts = {}
    for model in (Transaction, Budget, Goal, ChatMessage, ChatSession, AgentLog):
        result = await session.execute(delete(model))
        counts[model.__tablename__] = result.rowcount
    await session.commit()
    return counts


async def demo_data_status(session: AsyncSession) -> dict:
    demo_user = await session.scalar(select(User).where(User.email == DEMO_USER_EMAIL))
    if demo_user is None:
        return {"seeded": False, "users": 0, "transactions": 0, "budgets": 0, "goals": 0, "stale": False}

    tx_count = len((await session.scalars(select(Transaction).where(Transaction.user_id == demo_user.id))).all())
    budget_count = len((await session.scalars(select(Budget).where(Budget.user_id == demo_user.id))).all())
    goal_count = len((await session.scalars(select(Goal).where(Goal.user_id == demo_user.id))).all())
    user_count = len((await session.scalars(select(User))).all())

    # True when any demo account (flagship or the 4 mock personas) is missing a
    # transaction for the current calendar month — a nudge to hit "Nạp dữ liệu" again
    # before a demo, since seeding never runs on its own (see seed_demo_data).
    month_start = date.today().replace(day=1)
    demo_emails = [DEMO_USER_EMAIL] + [spec["email"] for spec in MOCK_USERS]
    demo_accounts = (await session.scalars(select(User).where(User.email.in_(demo_emails)))).all()
    stale = False
    for account in demo_accounts:
        has_current_month_tx = await session.scalar(
            select(Transaction).where(Transaction.user_id == account.id, Transaction.tx_date >= month_start).limit(1)
        )
        if has_current_month_tx is None:
            stale = True
            break

    return {
        "seeded": tx_count > 0, "users": user_count, "transactions": tx_count,
        "budgets": budget_count, "goals": goal_count, "stale": stale,
    }
