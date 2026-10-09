from __future__ import annotations

import enum
from datetime import date, datetime, time

from sqlalchemy import Enum as SqlEnum
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from src.db.base import Base


class Role(enum.StrEnum):
    user = "user"
    admin = "admin"


class AdminRole(enum.StrEnum):
    super_admin = "super_admin"
    reviewer = "reviewer"
    read_only = "read_only"


class AccountStatus(enum.StrEnum):
    active = "active"
    locked = "locked"


class AuthProvider(enum.StrEnum):
    password = "password"
    google = "google"
    phone = "phone"


class OtpChannel(enum.StrEnum):
    email = "email"
    sms = "sms"


class OtpPurpose(enum.StrEnum):
    registration = "registration"
    password_reset = "password_reset"


class TxType(enum.StrEnum):
    chi = "chi"
    thu = "thu"


class TxStatus(enum.StrEnum):
    hoan_thanh = "hoan_thanh"
    cho_xu_ly = "cho_xu_ly"
    that_bai = "that_bai"


class TxSource(enum.StrEnum):
    manual = "manual"
    csv_import = "csv_import"
    ocr = "ocr"
    ai_agent = "ai_agent"
    sepay = "sepay"


class ChatRole(enum.StrEnum):
    user = "user"
    ai = "ai"


class ApprovalStatus(enum.StrEnum):
    approved = "approved"
    rejected = "rejected"
    pending = "pending"


class ActionSource(enum.StrEnum):
    user = "user"
    admin = "admin"
    ai_agent = "ai_agent"


class AgentStatus(enum.StrEnum):
    success = "success"
    error = "error"


class NotificationType(enum.StrEnum):
    budget_warning = "budget_warning"
    budget_exceeded = "budget_exceeded"
    goal_milestone = "goal_milestone"
    goal_completed = "goal_completed"
    spending_pattern_alert = "spending_pattern_alert"
    payday_spending_spike = "payday_spending_spike"
    small_purchase_streak = "small_purchase_streak"


class NotificationSeverity(enum.StrEnum):
    info = "info"
    warning = "warning"
    danger = "danger"


class RecurringFrequency(enum.StrEnum):
    monthly = "monthly"
    quarterly = "quarterly"
    yearly = "yearly"


class RecurringStatus(enum.StrEnum):
    pending_confirmation = "pending_confirmation"
    confirmed = "confirmed"
    dismissed = "dismissed"


class BankProvider(enum.StrEnum):
    sepay = "sepay"
    sepay_bankhub = "sepay_bankhub"


class BankConnectionStatus(enum.StrEnum):
    connected = "connected"
    disconnected = "disconnected"
    error = "error"


class BalanceSource(enum.StrEnum):
    real = "real"
    estimated = "estimated"


class ClassificationStatus(enum.StrEnum):
    """Outcome of auto-categorization for one bank-synced transaction — distinct
    from TxStatus (which tracks whether the money has settled, not whether it's
    been sorted into a category)."""

    classified = "classified"
    needs_review = "needs_review"
    failed = "failed"
    skipped = "skipped"


class SubscriptionTier(enum.StrEnum):
    free = "free"
    plus = "plus"
    pro = "pro"


class SubscriptionStatus(enum.StrEnum):
    active = "active"
    expired = "expired"


class BillingCycle(enum.StrEnum):
    monthly = "monthly"
    yearly = "yearly"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), unique=True, index=True, default=None)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    auth_provider: Mapped[AuthProvider] = mapped_column(SqlEnum(AuthProvider), default=AuthProvider.password)
    provider_user_id: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    email_verified: Mapped[bool] = mapped_column(default=False)
    phone_verified: Mapped[bool] = mapped_column(default=False)
    role: Mapped[Role] = mapped_column(SqlEnum(Role), default=Role.user)
    # Kept as a string rather than a database enum so permissions can evolve without
    # risky PostgreSQL enum migrations. Existing admins with NULL are treated as
    # super_admin for backwards compatibility during rollout.
    admin_role: Mapped[str | None] = mapped_column(String(20), default=None)
    status: Mapped[AccountStatus] = mapped_column(SqlEnum(AccountStatus), default=AccountStatus.active)
    # Wrong-password counter for /auth/login (password accounts only — Google login
    # never touches this). Reset to 0 on a successful login or password reset; once it
    # reaches Settings.login_lockout_threshold, login is refused outright (even with the
    # correct password) until the user resets their password — see src/api/auth.py.
    failed_login_attempts: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    # User-declared payday, not detected — takes priority over both the confirmed-
    # recurring-income pattern and the estimated-from-history fallback in
    # frontend/lib/analytics.ts's estimateNextPayday. Settable from Settings or by
    # asking the agent to remember it (src/agents/tools/payday_tools.py) — never
    # written by the agent without the user stating it themselves.
    payday_day_of_month: Mapped[int | None] = mapped_column(default=None)
    expected_salary_amount: Mapped[int | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # SePay Bank Hub company xid for this user (src/services/bankhub_client.py) — created
    # lazily on their first self-service bank link, never eagerly at signup.
    bankhub_company_xid: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)

    transactions: Mapped[list[Transaction]] = relationship(back_populates="user", cascade="all, delete-orphan")
    budgets: Mapped[list[Budget]] = relationship(back_populates="user", cascade="all, delete-orphan")
    goals: Mapped[list[Goal]] = relationship(back_populates="user", cascade="all, delete-orphan")
    chat_messages: Mapped[list[ChatMessage]] = relationship(back_populates="user", cascade="all, delete-orphan")
    chat_sessions: Mapped[list[ChatSession]] = relationship(back_populates="user", cascade="all, delete-orphan")
    notifications: Mapped[list[Notification]] = relationship(back_populates="user", cascade="all, delete-orphan")
    bank_accounts: Mapped[list[BankAccount]] = relationship(back_populates="user", cascade="all, delete-orphan")
    cash_account: Mapped[CashAccount | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    subscription: Mapped[Subscription | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class OtpChallenge(Base):
    __tablename__ = "otp_challenges"

    id: Mapped[int] = mapped_column(primary_key=True)
    channel: Mapped[OtpChannel] = mapped_column(SqlEnum(OtpChannel))
    purpose: Mapped[OtpPurpose] = mapped_column(SqlEnum(OtpPurpose), default=OtpPurpose.registration)
    destination: Mapped[str] = mapped_column(String(255), index=True)
    code_hash: Mapped[str] = mapped_column(String(255))
    pending_name: Mapped[str] = mapped_column(String(255))
    pending_password_hash: Mapped[str | None] = mapped_column(String(255), default=None)
    provider_user_id: Mapped[str | None] = mapped_column(String(255), default=None)
    attempts: Mapped[int] = mapped_column(default=0)
    expires_at: Mapped[datetime] = mapped_column()
    consumed_at: Mapped[datetime | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class Category(Base):
    """`user_id` NULL = global/system category (admin-managed, visible to everyone).
    `user_id` set = personal category, visible only to that user — created either by
    the user themselves or proposed by the AI agent (HITL). Uniqueness is enforced by
    the two partial indexes below rather than one flat (name, type) constraint, since
    two different users (or a user and the global set) are allowed to reuse the same
    category name."""

    __tablename__ = "categories"
    __table_args__ = (
        Index(
            "uq_category_global_name_type", "name", "type", unique=True,
            sqlite_where=text("user_id IS NULL"), postgresql_where=text("user_id IS NULL"),
        ),
        Index(
            "uq_category_personal_user_name_type", "user_id", "name", "type", unique=True,
            sqlite_where=text("user_id IS NOT NULL"), postgresql_where=text("user_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, default=None)
    name: Mapped[str] = mapped_column(String(100))
    icon: Mapped[str] = mapped_column(String(16), default="")
    color: Mapped[str] = mapped_column(String(16), default="#94a3b8")
    type: Mapped[TxType] = mapped_column(SqlEnum(TxType))
    is_default: Mapped[bool] = mapped_column(default=True)

    transactions: Mapped[list[Transaction]] = relationship(back_populates="category")
    budgets: Mapped[list[Budget]] = relationship(back_populates="category")


class BankAccount(Base):
    """A bank account linked for automatic transaction sync via a payment gateway
    (currently SePay — see src/api/sepay.py webhook + src/services/bank_sync.py).
    One SePay merchant account (SEPAY_API_TOKEN) backs the whole app;
    `sepay_bank_account_id` is the id SePay assigns that bank account (from
    GET /v2/bank-accounts), used to route an incoming webhook to the right
    Finmate user. `account_number_hash` is an HMAC of the full account number
    (never stored in the clear) used as a fallback matcher when a webhook's
    `accountNumber` needs to be looked up directly. `current_balance` is the
    balance SePay/the bank reported for THIS account — independent of the
    app-wide wallet balance, which stays computed live from `transactions`
    (see src/services/wallet.py) and is unaffected by this table."""

    __tablename__ = "bank_accounts"
    __table_args__ = (
        UniqueConstraint("provider", "sepay_bank_account_id", name="uq_bank_account_provider_sepay_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[BankProvider] = mapped_column(SqlEnum(BankProvider), default=BankProvider.sepay)
    bank_name: Mapped[str] = mapped_column(String(100))
    account_number_masked: Mapped[str] = mapped_column(String(30))
    account_number_hash: Mapped[str] = mapped_column(String(64), index=True)
    sepay_bank_account_id: Mapped[str] = mapped_column(String(64))
    current_balance: Mapped[int | None] = mapped_column(default=None)
    balance_source: Mapped[BalanceSource | None] = mapped_column(SqlEnum(BalanceSource), default=None)
    connection_status: Mapped[BankConnectionStatus] = mapped_column(
        SqlEnum(BankConnectionStatus), default=BankConnectionStatus.connected
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    user: Mapped[User] = relationship(back_populates="bank_accounts")
    transactions: Mapped[list[Transaction]] = relationship(back_populates="bank_account")


class CashAccount(Base):
    """A manually self-reported pool of money — cash on hand, or any balance the
    user wants to track that isn't a real linked bank account. Unlike BankAccount
    there's no external provider to sync a real balance from, so `opening_balance`
    (a one-time correction for money the user already had before tracking it in
    Finmate) plus the sum of this account's own transactions IS the balance — see
    get_wallet_balance/get_cash_balance in src/services/wallet.py. Created lazily
    on first use (get_or_create_cash_account), same as bankhub_company_xid above,
    rather than backfilled for every user at migration time. At most one per user
    for now — the app doesn't yet support multiple manual cash pockets."""

    __tablename__ = "cash_accounts"
    __table_args__ = (UniqueConstraint("user_id", name="uq_cash_account_user"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100), default="Tiền mặt")
    opening_balance: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    user: Mapped[User] = relationship(back_populates="cash_account")
    transactions: Mapped[list[Transaction]] = relationship(back_populates="cash_account")


class Subscription(Base):
    """One row per user (backfilled to `free` for every existing user at migration
    time, unlike CashAccount/bankhub_company_xid above which are created lazily —
    every user needs a resolvable tier from day one so `_resolve_chat_route`/quota
    checks never have to special-case a missing row). No payment/gateway integration
    yet — `tier`/`current_period_end` are set by hand (demo seed data, or the admin
    endpoint) rather than through a real checkout flow. `current_period_end` is None
    for `free` (nothing to expire), and for a paid tier reflects `billing_cycle`
    (today +30d for monthly, +365d for yearly) — set by the self-service upgrade
    endpoint (src/api/usage.py); a manual admin grant with no explicit date falls back
    to a flat far-future date instead, since there's no real cycle to time it against."""

    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("user_id", name="uq_subscription_user"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    tier: Mapped[SubscriptionTier] = mapped_column(SqlEnum(SubscriptionTier), default=SubscriptionTier.free)
    status: Mapped[SubscriptionStatus] = mapped_column(SqlEnum(SubscriptionStatus), default=SubscriptionStatus.active)
    billing_cycle: Mapped[BillingCycle] = mapped_column(SqlEnum(BillingCycle), default=BillingCycle.monthly)
    current_period_end: Mapped[date | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    user: Mapped[User] = relationship(back_populates="subscription")


class SubscriptionUpgradeRequest(Base):
    """A user asking for a paid tier, since there's no real checkout flow to do it
    themselves (see Subscription's docstring) — this is the self-service half of that:
    the user picks a plan, an admin sees it and actually grants it via
    PUT /admin/users/{id}/subscription, which auto-resolves the matching pending
    request rather than needing a separate approve/reject endpoint. Reuses
    ApprovalStatus (already the app's "user asked, someone with authority decides"
    enum for HITL transaction proposals) instead of inventing a parallel one."""

    __tablename__ = "subscription_upgrade_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    requested_tier: Mapped[SubscriptionTier] = mapped_column(SqlEnum(SubscriptionTier))
    status: Mapped[ApprovalStatus] = mapped_column(SqlEnum(ApprovalStatus), default=ApprovalStatus.pending, index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(default=None)

    user: Mapped[User] = relationship()


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        # Allows NULL freely (manual/csv/ocr/ai_agent transactions never set
        # external_transaction_id) while still stopping the same provider transaction
        # id from being inserted twice — same partial-unique-index pattern as
        # Category's global/personal split above.
        Index(
            "uq_transaction_source_external_id", "source", "external_transaction_id", unique=True,
            sqlite_where=text("external_transaction_id IS NOT NULL"),
            postgresql_where=text("external_transaction_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    bank_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("bank_accounts.id", ondelete="SET NULL"), index=True, default=None
    )
    # Set when the user tags a manually-entered transaction as cash (TransactionCreate/
    # Update's is_cash flag, resolved server-side — see src/api/transactions.py) — never
    # client-supplied directly, so there's no cash_account_id IDOR to worry about the way
    # category_id has resolve_owned_category_id. CSV import, OCR, and AI-agent-created
    # transactions don't set this yet (no cash signal in a bank statement/receipt/chat).
    cash_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("cash_accounts.id", ondelete="SET NULL"), index=True, default=None
    )
    tx_date: Mapped[date] = mapped_column(index=True)
    # Real time-of-day, when the source actually reports one (bank statement CSV
    # exports and the SePay/BankHub webhooks both carry it — see src/services/
    # csv_import.py and src/services/bank_sync.py). None for manual/OCR/AI-agent
    # entries, which have no real transaction time to capture — never guessed.
    tx_time: Mapped[time | None] = mapped_column(default=None)
    description: Mapped[str] = mapped_column(String(500))
    type: Mapped[TxType] = mapped_column(SqlEnum(TxType))
    amount: Mapped[int] = mapped_column()  # whole VND (đồng); negative = expense, positive = income
    payment_method: Mapped[str | None] = mapped_column(String(50), default=None)
    note: Mapped[str | None] = mapped_column(Text, default=None)
    status: Mapped[TxStatus] = mapped_column(SqlEnum(TxStatus), default=TxStatus.hoan_thanh)
    source: Mapped[TxSource] = mapped_column(SqlEnum(TxSource), default=TxSource.manual)
    # Set on a `thu` (income) row to point back at the `chi` (expense) row it refunds —
    # e.g. a store refund, a reversed/cancelled payment. Lets spending aggregation
    # (see src/services/analytics.py's category_spent_range) net the two out instead of
    # counting both as independent real income/expense, which is what was inflating
    # budgets/reports/AI insights before this column existed. Never auto-detected from
    # description text — only set explicitly (user action or a future reconciled bank
    # feed), same "don't infer from free text" discipline as merchant/category above.
    linked_transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), index=True, default=None
    )
    # True on BOTH legs of a transfer between two of this same user's own accounts (e.g.
    # bank A -> bank B) — unlike a refund, a transfer isn't "net spending minus a
    # correction", it's not real income or real expense at all, so aggregation excludes
    # these rows entirely rather than netting them (see analytics.py). Never
    # auto-detected from description text — only set explicitly by the user confirming a
    # suggested match (see findInternalTransferSuggestion), same discipline as
    # linked_transaction_id above.
    is_internal_transfer: Mapped[bool] = mapped_column(default=False)
    # external_transaction_id/reference_code are only ever set for source=sepay
    # (bank-synced) transactions. classification_confidence/status are set by any AI
    # auto-categorization call site — the SePay webhook, propose_create_transaction
    # (src/agents/tools/action_tools.py), and scripts/backfill_categories.py — whenever
    # a category was AI-suggested rather than picked by the user.
    external_transaction_id: Mapped[str | None] = mapped_column(String(100), default=None)
    reference_code: Mapped[str | None] = mapped_column(String(100), default=None)
    classification_confidence: Mapped[float | None] = mapped_column(default=None)
    classification_status: Mapped[ClassificationStatus | None] = mapped_column(
        SqlEnum(ClassificationStatus), default=None
    )
    # Clean merchant/payee name extracted by the same AI call that suggests a category
    # (src/services/categorization.py) — e.g. "MBBANK.499384.CIRCLEK HCMC" -> "Circle K".
    # Same discipline as category suggestions: null rather than a guessed name when the
    # raw description doesn't clearly identify a merchant, never fabricated.
    merchant: Mapped[str | None] = mapped_column(String(120), default=None)
    # Sanitized copy of the provider payload for reconciliation — never includes the
    # webhook's own auth header/signature (stripped before storing, see src/api/sepay.py).
    raw_payload: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped[User] = relationship(back_populates="transactions")
    category: Mapped[Category | None] = relationship(back_populates="transactions")
    bank_account: Mapped[BankAccount | None] = relationship(back_populates="transactions")
    cash_account: Mapped[CashAccount | None] = relationship(back_populates="transactions")


class Budget(Base):
    __tablename__ = "budgets"
    __table_args__ = (UniqueConstraint("user_id", "category_id", "period", name="uq_budget_user_cat_period"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"))
    period: Mapped[str] = mapped_column(String(7))  # "YYYY-MM"
    limit_amount: Mapped[int] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped[User] = relationship(back_populates="budgets")
    category: Mapped[Category] = relationship(back_populates="budgets")


class OverallBudget(Base):
    """A total spending cap for one month, independent of any per-category Budget —
    tracks the user's whole month, not a single category."""

    __tablename__ = "overall_budgets"
    __table_args__ = (UniqueConstraint("user_id", "period", name="uq_overall_budget_user_period"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    period: Mapped[str] = mapped_column(String(7))  # "YYYY-MM"
    limit_amount: Mapped[int] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped[User] = relationship()


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    icon: Mapped[str] = mapped_column(String(16), default="🎯")
    target_amount: Mapped[int] = mapped_column()
    saved_amount: Mapped[int] = mapped_column(default=0)
    deadline: Mapped[date | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped[User] = relationship(back_populates="goals")


class ChatSession(Base):
    """One conversation thread — the unit the "Lịch sử hoạt động" panel lists and
    switches between. `title` is set from the first user message once it arrives
    (a session created by "Trò chuyện mới" starts titleless until then)."""

    __tablename__ = "chat_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str | None] = mapped_column(String(120), default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now(), index=True)

    user: Mapped[User] = relationship(back_populates="chat_sessions")
    messages: Mapped[list[ChatMessage]] = relationship(back_populates="session", cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("chat_sessions.id", ondelete="CASCADE"), index=True)
    role: Mapped[ChatRole] = mapped_column(SqlEnum(ChatRole))
    content: Mapped[str] = mapped_column(Text)
    # Set on an AI message that created one or more pending HITL proposals, so the "Xem
    # đề xuất" button(s) can be re-shown after the chat history is reloaded (e.g. after
    # navigating away and back), not just for the live in-session response. JSON-encoded
    # list of AuditLog ids — one turn describing several expenses at once ("60k xăng, 30k
    # trà chanh, 3k gửi xe") creates one propose_create_transaction proposal per expense,
    # not just one; a single FK column here used to silently keep only the first,
    # orphaning the rest as pending forever with no UI to act on them.
    proposal_ids_json: Mapped[str | None] = mapped_column(Text, default=None)
    # Thumbs up/down on an AI message, set by the user who received it — "up"/"down"/None
    # (unrated). Powers the admin Quality metric (feedback rate), a proxy for perceived
    # answer quality since there's no automated hallucination/faithfulness check.
    feedback: Mapped[str | None] = mapped_column(String(4), default=None)
    # The one UI widget (chart/dashboard/budget card/goal simulation/transaction list or
    # detail — src/api/routes.py's _pick_single_widget already guarantees at most one per
    # turn) this AI message rendered, so reloading chat history shows it again instead of
    # only the surrounding text — same reasoning as `proposal_id` above. JSON-encoded as
    # {"kind": "chart_data", "data": {...}}; NULL when the turn produced no widget.
    widget_json: Mapped[str | None] = mapped_column(Text, default=None)
    # Web/knowledge-base citations this AI message cited (src/models/schemas.py
    # WebCitation, JSON-encoded as a list) — same reload-survival reasoning as
    # widget_json: without this, the "Nguồn tham khảo" sidebar goes empty on reload
    # even though the answer was properly sourced. NULL/empty when the turn cited
    # nothing.
    citations_json: Mapped[str | None] = mapped_column(Text, default=None)
    # Set on a USER message that attached an image (receipt/CSV upload in the chat UI —
    # src/api/routes.py's upload_chat_image saves it under data/chat_uploads/{user_id}/
    # and returns this URL). Without persisting it, the picture only ever existed as a
    # browser-local blob: URL — gone the moment the tab reloads or the user switches to
    # another session and back, leaving a raw filename in its place instead of the photo.
    image_url: Mapped[str | None] = mapped_column(String(500), default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)

    user: Mapped[User] = relationship(back_populates="chat_messages")
    session: Mapped[ChatSession] = relationship(back_populates="messages")


class UserMemory(Base):
    """A durable, qualitative fact about a user — remembered across conversations,
    beyond the ~20-message replay window in src/api/routes.py. Written by the agent's
    `remember_preference` tool (src/agents/tools/memory_tools.py) when the user shares
    something worth keeping in mind (preferences, circumstances, long-term goals) —
    NEVER a financial number, which must always be recomputed from real transaction
    data, never cached here. No HITL approval needed (not a financial action), but the
    user can view/delete every entry themselves (src/api/memory.py) — required for
    trust and PDPA (right to erasure)."""

    __tablename__ = "user_memories"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    content: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)

    user: Mapped[User] = relationship()


class AgentLog(Base):
    """Per-invocation trace of the LangGraph agent — powers the admin 'Agent Logs' view."""

    __tablename__ = "agent_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # Correlation id from the HTTP request that produced this log row (see
    # src/services/request_context.py + main.py's middleware) — lets an admin match a
    # log line in the server console back to the exact request that emitted it.
    request_id: Mapped[str | None] = mapped_column(String(32), index=True, default=None)
    request_type: Mapped[str] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(64), default=None)
    agent_version: Mapped[str | None] = mapped_column(String(64), default=None)
    tool_calls: Mapped[str | None] = mapped_column(Text, default=None)
    tokens: Mapped[int | None] = mapped_column(default=None)
    prompt_tokens: Mapped[int | None] = mapped_column(default=None)
    completion_tokens: Mapped[int | None] = mapped_column(default=None)
    # Prompt-cache-hit portion of prompt_tokens, as reported by the provider (OpenAI's
    # automatic prompt caching on the system prompt + tool schemas) — None when the
    # provider doesn't report it. Lets cost_usd below reflect the real discounted price.
    cached_tokens: Mapped[int | None] = mapped_column(default=None)
    # USD, computed from prompt/completion/cached tokens against a static per-model price
    # table (src/services/cost.py) — None when the model isn't in that table, never guessed.
    cost_usd: Mapped[float | None] = mapped_column(default=None)
    latency_ms: Mapped[int | None] = mapped_column(default=None)
    status: Mapped[AgentStatus] = mapped_column(SqlEnum(AgentStatus), default=AgentStatus.success)
    error_message: Mapped[str | None] = mapped_column(Text, default=None)
    # Coarse failure category from src/services/llm.py's classify_llm_error() — set only
    # when status is error. A plain "error" boolean can't tell an admin whether to wait
    # out a rate limit, rotate a revoked key, or suspect a full provider outage; None
    # when the failure wasn't a recognized provider-SDK exception (e.g. a bug in our own
    # code), never guessed.
    error_category: Mapped[str | None] = mapped_column(String(32), default=None)
    # Set by src/services/injection_detection.py's regex pre-check on the user's message,
    # before the agent runs — log-only signal for the admin Agent Logs view, never blocks
    # or alters the turn (the agent's own system prompt still handles the real response).
    flagged_injection: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    injection_patterns: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)

    tool_call_details: Mapped[list[AgentToolCall]] = relationship(
        back_populates="agent_log", cascade="all, delete-orphan"
    )


class AgentToolCall(Base):
    """One tool invocation within an AgentLog turn — real per-tool latency and
    success/failure captured via a LangChain callback (src/services/tool_tracking.py),
    not guessed from the tool's return text. Powers per-tool reliability stats in admin
    that a single flat AgentLog.tool_calls string can't answer (e.g. 'which tool fails
    most often', 'which tool is slowest')."""

    __tablename__ = "agent_tool_calls"

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_log_id: Mapped[int] = mapped_column(ForeignKey("agent_logs.id", ondelete="CASCADE"), index=True)
    tool_name: Mapped[str] = mapped_column(String(100), index=True)
    duration_ms: Mapped[int] = mapped_column()
    success: Mapped[bool] = mapped_column()
    error_message: Mapped[str | None] = mapped_column(Text, default=None)
    # Coarse category from src/services/tool_tracking.py's classify_tool_error() — set
    # only when success is False. None when the failure wasn't one of the recognized
    # exception types (e.g. a bug in the tool's own code), never guessed.
    error_category: Mapped[str | None] = mapped_column(String(32), default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)

    agent_log: Mapped[AgentLog] = relationship(back_populates="tool_call_details")


class RagQueryLog(Base):
    """One retrieval-tool call's query and outcome, captured per chat turn — covers both
    search_knowledge (local RAG over knowledge_base/*.md) and research_web (OpenAI web
    search), distinguished by tool_name. Exists because both fail soft — an empty result
    still registers as a *successful* AgentToolCall, so that table alone can't tell 'the
    tool didn't crash' apart from 'the tool found nothing relevant'. This is the only
    record of which real user queries returned zero results (a knowledge-base content gap
    for search_knowledge, a sourcing/config issue for research_web) and which sources
    actually get cited over time — data the generic per-tool reliability stats can't
    answer."""

    __tablename__ = "rag_query_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_log_id: Mapped[int] = mapped_column(ForeignKey("agent_logs.id", ondelete="CASCADE"), index=True)
    tool_name: Mapped[str] = mapped_column(String(50), index=True, default="search_knowledge")
    query: Mapped[str] = mapped_column(String(500))
    result_count: Mapped[int] = mapped_column()
    # "; "-joined cited doc titles, empty/None when result_count is 0 — same join
    # convention as AgentLog.tool_calls, avoids a second join table for a handful of titles.
    cited_titles: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class AuditLog(Base):
    """Record of any state-changing action (user, admin, or AI-proposed-then-approved)."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # The subject and actor are intentionally separate: user_id is the account whose
    # data changed; actor_user_id is the admin/user that performed the operation.
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(255))
    old_value: Mapped[str | None] = mapped_column(Text, default=None)
    new_value: Mapped[str | None] = mapped_column(Text, default=None)
    source: Mapped[ActionSource] = mapped_column(SqlEnum(ActionSource), default=ActionSource.user)
    approval: Mapped[ApprovalStatus] = mapped_column(SqlEnum(ApprovalStatus), default=ApprovalStatus.approved)
    result: Mapped[str] = mapped_column(String(50), default="success")
    # JSON string describing the concrete write to apply on approval, e.g.
    # {"type": "update_budget", "category_id": 1, "period": "2025-08", "new_limit_amount": 300000}
    # Only set for pending AI-proposed actions (source=ai_agent, approval=pending).
    action_payload: Mapped[str | None] = mapped_column(Text, default=None)
    review_notes: Mapped[str | None] = mapped_column(String(500), default=None)
    # Set when approving this proposal created a real Transaction row (only for
    # action_payload's type == "create_transaction") — lets the chat UI's "Xem giao
    # dịch" link jump straight to it on the Transactions page instead of just saying
    # "approved" with no way to find what was actually written.
    result_transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), default=None
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class SystemSetting(Base):
    """Generic admin-toggleable key/value config, checked live on every request that
    cares about it — unlike Settings (.env, loaded once at process startup), a row
    here takes effect immediately with no redeploy. Exists for the AI kill switch
    (key='chat_enabled'): an incident during production hours shouldn't require
    waiting on a full Railway build+deploy cycle just to stop the bleeding. A missing
    row means "not overridden", not "disabled" — callers must fail open to normal
    operation, never fail closed to disabled, when the key has never been set."""

    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
    updated_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)


class AlertHistory(Base):
    """One row per ops-alert state *transition* (fired or cleared) — not one row per
    scheduler tick, which runs every ALERT_CHECK_INTERVAL_MINUTES and would otherwise
    write a mostly-redundant "still normal" row forever. src/services/alerts.py's
    in-memory _active_alerts set already tracks current state for de-duping repeat
    emails; this table is the durable history that lets admin see incident timelines
    (when did X start, how long did it last) instead of only the live snapshot
    evaluate_ops_alerts() returns."""

    __tablename__ = "alert_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(50), index=True)
    label: Mapped[str] = mapped_column(String(200))
    event: Mapped[str] = mapped_column(String(10))  # "fired" | "cleared"
    status: Mapped[str] = mapped_column(String(20))
    value: Mapped[float | None] = mapped_column(default=None)
    threshold: Mapped[float | None] = mapped_column(default=None)
    unit: Mapped[str | None] = mapped_column(String(20), default=None)
    message: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class Notification(Base):
    """Write-triggered proactive nudge (e.g. a budget crossing 90%/100%, a goal
    hitting a milestone) — created by src/services/notifications.py right after
    the transaction/contribution that caused it, not on a schedule."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    type: Mapped[NotificationType] = mapped_column(SqlEnum(NotificationType))
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text)
    severity: Mapped[NotificationSeverity] = mapped_column(SqlEnum(NotificationSeverity), default=NotificationSeverity.info)
    ref_type: Mapped[str] = mapped_column(String(50))  # "budget" | "goal"
    ref_id: Mapped[int | None] = mapped_column(default=None)
    read_at: Mapped[datetime | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)

    user: Mapped[User] = relationship(back_populates="notifications")


class RecurringTransaction(Base):
    """A detected repeating spend/income pattern — created by
    src/services/recurring.py after a CSV/Excel import, by grouping the user's
    transactions on (type, normalized description) and checking whether the gaps
    between occurrences are consistent with a monthly/quarterly/yearly cadence. Starts
    as pending_confirmation; the user confirms or dismisses it (HITL, same principle as
    propose_* tools — detection never silently creates anything the user didn't see)."""

    __tablename__ = "recurring_transactions"
    __table_args__ = (UniqueConstraint("user_id", "normalized_key", name="uq_recurring_user_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Grouping key transactions were matched on (type + normalized description) — not
    # shown to the user, used only to avoid re-proposing the same pattern twice.
    normalized_key: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(String(500))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), default=None)
    type: Mapped[TxType] = mapped_column(SqlEnum(TxType))
    amount: Mapped[int] = mapped_column()
    frequency: Mapped[RecurringFrequency] = mapped_column(SqlEnum(RecurringFrequency))
    occurrence_count: Mapped[int] = mapped_column()
    last_transaction_date: Mapped[date] = mapped_column()
    next_expected_date: Mapped[date] = mapped_column()
    status: Mapped[RecurringStatus] = mapped_column(SqlEnum(RecurringStatus), default=RecurringStatus.pending_confirmation)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)

    user: Mapped[User] = relationship()
    category: Mapped[Category | None] = relationship()
