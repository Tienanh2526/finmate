from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.db.models import (
    AccountStatus,
    AgentStatus,
    ApprovalStatus,
    AuthProvider,
    BalanceSource,
    BankConnectionStatus,
    BillingCycle,
    ChatRole,
    ClassificationStatus,
    NotificationSeverity,
    NotificationType,
    RecurringFrequency,
    RecurringStatus,
    Role,
    SubscriptionStatus,
    SubscriptionTier,
    TxSource,
    TxStatus,
    TxType,
)


class TtsRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000, description="Văn bản cần đọc thành tiếng")


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000, description="Tin nhắn từ user")
    session_id: int | None = Field(
        default=None,
        description="Phiên trò chuyện đang tiếp tục. None để bắt đầu phiên mới (server tự tạo và trả về trong response)",
    )
    voice_mode: bool = Field(
        default=False,
        description="True khi người dùng đang ở chế độ giọng nói (câu trả lời sẽ được đọc thành tiếng) — "
        "agent cần mô tả bằng lời các số liệu/nhận định chính khi gọi tool biểu đồ/widget, thay vì chỉ nói "
        "'đã hiển thị' như khi trả lời dạng chữ (người dùng không nhìn thấy màn hình lúc đó).",
    )
    chart_context: "ChartData | None" = Field(
        default=None,
        description="Đính kèm khi người dùng bấm nút 'Hỏi AI phân tích biểu đồ này' — đúng dữ liệu của "
        "biểu đồ đang hiển thị trên màn hình, do frontend gửi lại thay vì để agent tự suy luận lại từ "
        "tiêu đề. Khi có mặt, backend trả lời bằng một lần gọi LLM tổng hợp riêng, tách khỏi agent chính, "
        "để tránh xung đột với các quy tắc 'trả lời ngắn gọn, không liệt kê số liệu' áp dụng cho lượt "
        "hiển thị biểu đồ ban đầu.",
    )


class UserInputRequest(BaseModel):
    input_type: Literal["date", "choice", "amount", "confirm"]
    prompt: str
    options: list[str] | None = None


class ChartPoint(BaseModel):
    label: str
    value: int | None = None
    income: int | None = None
    expense: int | None = None
    target: int | None = Field(default=None, description="Đặt cho goal_progress — mục tiêu cần đạt, để vẽ thanh 'còn thiếu'")
    color: str | None = None


class ChartData(BaseModel):
    chart_type: Literal["pie", "bar", "line"]
    title: str
    data: list[ChartPoint]


ChatRequest.model_rebuild()


class DashboardCategoryStat(BaseModel):
    name: str
    amount: int


class DashboardBudgetStat(BaseModel):
    total: int
    over_limit: int


class DashboardGoalStat(BaseModel):
    count: int
    total_saved: int
    total_target: int


class DashboardSummary(BaseModel):
    period: str
    income: int
    expense: int
    balance: int
    savings_rate: float | None = None
    top_category: DashboardCategoryStat | None = None
    budget: DashboardBudgetStat
    goals: DashboardGoalStat


class BudgetCard(BaseModel):
    category: str
    icon: str
    color: str
    period: str
    spent: int
    limit: int
    remaining: int
    days_left: int


class TransactionListItem(BaseModel):
    code: str
    tx_date: date
    description: str
    category_name: str | None = None
    type: TxType
    amount: int
    linked_transaction_id: int | None = Field(
        default=None, description="Set trên một dòng `thu` là refund của dòng `chi` này — dùng để net tổng widget"
    )


class TransactionListData(BaseModel):
    transactions: list[TransactionListItem]
    total_chi_net: int | None = Field(
        default=None,
        description="Tổng chi ĐÃ NET hoàn tiền trên đúng tập giao dịch cuối cùng hiển thị — tính lại ở "
        "routes.py sau khi mọi bước lọc/sửa xong, không lấy từ artifact gốc của tool (có thể đã bị lọc "
        "lại). None nếu danh sách rỗng.",
    )
    total_thu_net: int | None = Field(
        default=None, description="Tổng thu, loại trừ các dòng là hoàn tiền đã liên kết. None nếu danh sách rỗng."
    )


class TopExpenseCompare(BaseModel):
    """'Khoản chi/thu nào lớn nhất' — the single biggest transaction for the asked-about
    month, with the same for the prior month alongside it when the question also had
    comparison wording ('so với'/'so sánh'). `previous`/`previous_label`/`pct_change`
    are None when the question didn't ask for a comparison, or the prior month has no
    matching transaction to compare against."""

    current_label: str
    current: TransactionListItem
    previous_label: str | None = None
    previous: TransactionListItem | None = None
    pct_change: float | None = Field(
        default=None, description="% chênh lệch |current| so với |previous| — None nếu previous rỗng hoặc bằng 0"
    )


class TransactionDetail(BaseModel):
    code: str
    tx_date: date
    description: str
    category_name: str | None = None
    type: TxType
    amount: int
    payment_method: str | None = None
    note: str | None = None
    status: TxStatus
    source: TxSource
    created_at: datetime


class GoalSimulationPoint(BaseModel):
    month: str
    projected_saved: int


class GoalProjection(BaseModel):
    goal_name: str
    icon: str
    target_amount: int
    saved_amount: int
    remaining: int
    months_needed: int | None = Field(
        default=None, description="Số tháng cần để đạt mục tiêu với kịch bản này, None nếu kịch bản không tạo thêm tiết kiệm"
    )
    timeline: list[GoalSimulationPoint]


class GoalSimulation(BaseModel):
    avg_income: int
    avg_expense: int
    current_net: int
    extra_monthly_savings: int
    new_net: int
    horizon_months: int
    projections: list[GoalProjection]


class SpendingPersonality(BaseModel):
    """Real, DB-computed signals for the "chân dung chi tiêu" card — the model narrates
    around these numbers in its reply text, never invents its own. late_night_pct/
    late_night_sample_size are None/0 when too few transactions have a real tx_time
    (manual/OCR entries never do — only CSV/bank-sync sources capture it)."""

    period_label: str
    top_category_name: str | None = None
    top_category_pct: float | None = None
    weekend_pct: float | None = None
    volatility_pct: float | None = None
    savings_rate: float | None = None
    late_night_pct: float | None = None
    late_night_sample_size: int = 0


class WebCitation(BaseModel):
    title: str
    url: str
    cited_text: str | None = None
    source_tier: Literal["official", "academic", "nonprofit", "standard", "internal"] = "standard"


class ChatLogTurnResponse(BaseModel):
    session_id: int = Field(..., description="Phiên đã ghi lượt này vào — dùng cho các lượt kế tiếp")


class ChatResponse(BaseModel):
    session_id: int = Field(..., description="Phiên trò chuyện lượt này thuộc về — dùng cho các lượt chat tiếp theo")
    used_fallback_model: str | None = Field(
        default=None,
        description="Đặt khi lượt này dùng model dự phòng (provider chính đang lỗi liên tục hoặc vượt "
        "ngân sách ngày) thay vì model chính — None khi dùng model chính như bình thường",
    )
    citations: list[WebCitation] = Field(
        default_factory=list,
        description="Web citations returned by OpenAI web search grounding for this chat turn",
    )
    response: str = Field(..., description="Phản hồi từ agent")
    analysis: str = Field(default="", description="Phân tích nội bộ")
    message_id: int | None = Field(
        default=None, description="id của ChatMessage AI vừa tạo, dùng để gửi feedback (thumbs up/down)"
    )
    proposal_ids: list[int] = Field(
        default_factory=list, description="Các đề xuất HITL (audit_logs, approval=pending) được tạo trong lượt này"
    )
    user_input_request: UserInputRequest | None = Field(
        default=None, description="Đặt khi agent gọi request_user_input — frontend hiển thị widget tương ứng"
    )
    chart_data: ChartData | None = Field(
        default=None,
        description="Đặt khi agent gọi một trong các công cụ chart_* — số liệu tính thẳng từ DB, frontend vẽ biểu đồ trực tiếp",
    )
    dashboard_data: DashboardSummary | None = Field(
        default=None,
        description="Đặt khi agent gọi request_dashboard_summary — tổng quan tài chính thu gọn, số liệu tính thẳng từ DB",
    )
    budget_card: BudgetCard | None = Field(
        default=None,
        description="Đặt khi agent gọi request_budget_card — thẻ ngân sách một danh mục, số liệu tính thẳng từ DB",
    )
    goal_simulation: GoalSimulation | None = Field(
        default=None,
        description="Đặt khi agent gọi simulate_scenario — dự phóng what-if lên các mục tiêu tiết kiệm, số liệu tính thẳng từ DB",
    )
    transaction_list: TransactionListData | None = Field(
        default=None,
        description="Đặt khi agent gọi get_transactions — danh sách giao dịch kèm mã bấm được, số liệu tính thẳng từ DB",
    )
    transaction_detail: TransactionDetail | None = Field(
        default=None,
        description="Đặt khi agent gọi get_transaction_detail — chi tiết một giao dịch theo mã, số liệu tính thẳng từ DB",
    )
    top_expense_compare: TopExpenseCompare | None = Field(
        default=None,
        description="Đặt cho câu hỏi 'khoản/giao dịch nào lớn nhất' — khoản lớn nhất tháng được hỏi, kèm tháng trước để so sánh nếu câu hỏi có ý so sánh, số liệu tính thẳng từ DB",
    )
    spending_personality: SpendingPersonality | None = Field(
        default=None,
        description="Đặt khi agent gọi analyze_spending_personality — chân dung thói quen chi tiêu, số liệu tính thẳng từ DB",
    )
    suggested_replies: list[str] = Field(
        default_factory=list,
        description="Đặt khi agent gọi suggest_replies — gợi ý câu tiếp theo hiển thị dạng nút bấm",
    )


class ProposalRef(BaseModel):
    id: int
    # The proposal's CURRENT approval state, looked up fresh each time history is
    # replayed (see src/api/routes.py's _session_messages_out). Lets the frontend show
    # "Đã phê duyệt/Đã từ chối" correctly after a page reload instead of a stale "Xem đề
    # xuất" button for something already resolved (the message's own stored `content`
    # text never rewrites itself). None only if the AuditLog row somehow no longer
    # exists — audit_logs is append-only, so this shouldn't normally happen.
    approval: ApprovalStatus | None = None
    # Set only once approved and only for a "create_transaction" proposal — powers the
    # "Xem giao dịch" link surviving a reload, same reasoning as `approval` above.
    result_transaction_id: int | None = None


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: ChatRole
    content: str
    # One entry per pending-or-resolved HITL proposal this AI turn created (see
    # ChatMessage.proposal_ids_json) — a turn describing several expenses at once
    # ("60k xăng, 30k trà chanh, 3k gửi xe") creates one propose_create_transaction
    # proposal per expense, not just one.
    proposals: list[ProposalRef] = Field(default_factory=list)
    feedback: Literal["up", "down"] | None = None
    created_at: datetime
    # Deserialized from ChatMessage.widget_json (see src/api/routes.py
    # _widget_out_fields) — reloading chat history re-shows whichever ONE widget this
    # message rendered, same as the live response right after sending it.
    chart_data: ChartData | None = None
    dashboard_data: DashboardSummary | None = None
    budget_card: BudgetCard | None = None
    goal_simulation: GoalSimulation | None = None
    transaction_list: TransactionListData | None = None
    transaction_detail: TransactionDetail | None = None
    top_expense_compare: TopExpenseCompare | None = None
    spending_personality: SpendingPersonality | None = None
    # Same widget_json deserialization, for a turn logged via POST /chat/log-turn (the
    # chat UI's OCR/CSV-import preview, which runs outside the main agent loop — see
    # that endpoint's docstring). String forward refs: OcrScanResult/CsvImportPreview
    # are defined later in this file; ChatMessageOut.model_rebuild() at the bottom
    # resolves them at import time.
    ocr_result: "OcrScanResult | None" = None
    csv_preview: "CsvImportPreview | None" = None
    # Straight from ChatMessage.image_url (a USER message's attached picture, not a
    # widget) — re-shows the real photo instead of a raw filename on history reload.
    image_url: str | None = None
    # Deserialized from ChatMessage.citations_json — re-shows the "Nguồn tham khảo"
    # sidebar for this message on history reload, same reasoning as the widget fields.
    citations: list[WebCitation] = Field(default_factory=list)


class ChatSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str | None = Field(default=None, description="None khi phiên vừa tạo, chưa có tin nhắn nào")
    created_at: datetime
    updated_at: datetime


class UserMemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    content: str
    created_at: datetime


class ChatMessageFeedbackRequest(BaseModel):
    feedback: Literal["up", "down"] | None = Field(
        default=None, description="null xoá đánh giá đã có"
    )


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    icon: str
    color: str
    type: TxType
    is_default: bool
    user_id: int | None = Field(default=None, description="None = danh mục chung; có giá trị = danh mục riêng của user đó")


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    icon: str = "📦"
    color: str = "#94a3b8"
    type: TxType


class TransactionCreate(BaseModel):
    tx_date: date
    description: str = Field(..., min_length=1, max_length=500)
    type: TxType
    category_id: int | None = None
    amount: int = Field(..., description="VND nguyên; dương = thu, âm = chi")
    payment_method: str | None = None
    note: str | None = None
    merchant: str | None = Field(default=None, max_length=120)
    is_cash: bool = Field(
        default=False,
        description="Đánh dấu giao dịch này thuộc ví Tiền mặt — resolve thành cash_account_id ở server, "
        "không nhận id trực tiếp từ client (tránh IDOR).",
    )
    is_internal_transfer: bool = Field(
        default=False,
        description="True nếu đây là chuyển khoản nội bộ giữa các tài khoản của chính người dùng "
        "(loại khỏi cả thu lẫn chi khi tính tổng).",
    )


class TransactionUpdate(BaseModel):
    tx_date: date | None = None
    description: str | None = Field(default=None, min_length=1, max_length=500)
    type: TxType | None = None
    category_id: int | None = None
    amount: int | None = None
    payment_method: str | None = None
    note: str | None = None
    status: TxStatus | None = None
    merchant: str | None = Field(default=None, max_length=120)
    is_cash: bool | None = Field(default=None, description="None = không đổi; True/False = gắn/bỏ khỏi ví Tiền mặt")
    linked_transaction_id: int | None = Field(
        default=None,
        description="Chỉ set trên giao dịch Thu — id giao dịch Chi gốc mà khoản này hoàn tiền lại. "
        "Gửi null để bỏ liên kết.",
    )
    is_internal_transfer: bool | None = Field(
        default=None,
        description="True/False = đánh dấu/bỏ đánh dấu là chuyển khoản nội bộ giữa các tài khoản của "
        "chính người dùng (loại khỏi cả thu lẫn chi khi tính tổng). None = không đổi.",
    )


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    category_id: int | None
    bank_account_id: int | None = None
    cash_account_id: int | None = None
    tx_date: date
    description: str
    type: TxType
    amount: int
    payment_method: str | None
    note: str | None
    status: TxStatus
    source: TxSource
    reference_code: str | None = None
    classification_confidence: float | None = None
    classification_status: ClassificationStatus | None = None
    merchant: str | None = None
    linked_transaction_id: int | None = None
    is_internal_transfer: bool = False
    created_at: datetime


class BudgetCreate(BaseModel):
    category_id: int
    period: str = Field(..., pattern=r"^\d{4}-\d{2}$", description='"YYYY-MM"')
    limit_amount: int = Field(..., gt=0)


class BudgetUpdate(BaseModel):
    limit_amount: int = Field(..., gt=0)


class BudgetOut(BaseModel):
    id: int
    user_id: int
    category_id: int
    category_name: str
    period: str
    limit_amount: int
    spent: int = Field(..., description="Tổng chi tiêu thực tế trong kỳ, tính từ transactions")


class OverallBudgetCreate(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}-\d{2}$", description='"YYYY-MM"')
    limit_amount: int = Field(..., gt=0)


class OverallBudgetUpdate(BaseModel):
    limit_amount: int = Field(..., gt=0)


class OverallBudgetOut(BaseModel):
    id: int
    user_id: int
    period: str
    limit_amount: int
    spent: int = Field(..., description="Tổng chi tiêu thực tế toàn bộ danh mục trong kỳ")


class GoalCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    icon: str = "🎯"
    target_amount: int = Field(..., gt=0)
    deadline: date | None = None


class GoalUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    icon: str | None = None
    target_amount: int | None = Field(default=None, gt=0)
    deadline: date | None = None


class GoalContribution(BaseModel):
    amount: int = Field(..., description="Số tiền góp thêm vào mục tiêu (VND)")


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    icon: str
    target_amount: int
    saved_amount: int
    deadline: date | None
    created_at: datetime
    # Only ever populated by POST /goals right after creation (see check_goal_feasibility)
    # — advisory only, never blocks creation. None on every other response (list/update),
    # not recomputed there.
    feasibility_warning: str | None = None


class CashAccountOut(BaseModel):
    id: int
    name: str
    opening_balance: int
    balance: int = Field(..., description="opening_balance + tổng giao dịch đã gắn vào ví Tiền mặt")


class CashAccountUpdate(BaseModel):
    opening_balance: int = Field(
        ..., ge=0, description="Số dư tiền mặt bạn đã có trước khi bắt đầu ghi nhận trong Finmate"
    )


class WalletOut(BaseModel):
    user_id: int
    balance: int = Field(..., description="Tính live từ tổng các giao dịch (thu - chi) cộng số dư đầu kỳ tiền mặt")
    available_balance: int = Field(
        ...,
        description="balance trừ đi phần CÒN THIẾU (target_amount - saved_amount) của mọi mục tiêu có hạn hoàn "
        "thành — tiền đang \"cam kết\" cho mục tiêu, không tự do để chi. Tăng dần khi góp thêm tiền vào mục tiêu "
        "(phần còn thiếu giảm), dù balance không đổi vì góp tiền không di chuyển tiền thật.",
    )
    cash: CashAccountOut


class WalletTransferRequest(BaseModel):
    amount: int = Field(..., gt=0, description="Số tiền mock (VND)")
    direction: Literal["in", "out"] = Field(default="in", description="'in' = nạp tiền vào ví, 'out' = rút tiền khỏi ví")
    note: str | None = Field(default=None, max_length=255, description="Nội dung chuyển khoản (tùy chọn)")


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    action: str
    old_value: str | None
    new_value: str | None
    source: str
    approval: ApprovalStatus
    result: str
    created_at: datetime


class ProposalOut(BaseModel):
    id: int
    user_id: int | None
    action: str
    old_value: str | None
    new_value: str | None
    category_name: str | None
    approval: ApprovalStatus
    result: str
    created_at: datetime
    # Set only once approved and only for a "create_transaction" proposal — the chat
    # UI's "Xem giao dịch" link uses this to jump straight to the real row instead of
    # just saying "approved" with no way to find what was actually written.
    result_transaction_id: int | None = None


# ---- Bank accounts (SePay sync) ----


class BankAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    bank_name: str
    account_number_masked: str
    current_balance: int | None
    balance_source: BalanceSource | None
    connection_status: BankConnectionStatus
    last_synced_at: datetime | None
    created_at: datetime


class SepayAvailableAccountOut(BaseModel):
    """One bank account already added to the app's single SePay merchant account
    (from GET /v2/bank-accounts) that no Finmate user has linked yet.

    Deliberately excludes the account holder's real name: this list is visible to
    every Finmate user browsing available accounts to claim (single shared SePay
    merchant account, not per-user OAuth), so only bank name + masked number are
    shown — enough for someone to recognize their own account, without exposing
    another person's full legal name to every signed-up user."""

    sepay_bank_account_id: str
    bank_name: str
    account_number_masked: str


class BankAccountLinkRequest(BaseModel):
    sepay_bank_account_id: str = Field(..., min_length=1)


class BankHubLinkTokenOut(BaseModel):
    hosted_link_url: str
    expires_at: str | None = None


# ---- Auth ----


class LoginRequest(BaseModel):
    email: str = Field(..., description="Email")
    password: str


class AuthUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str | None
    phone: str | None
    avatar_url: str | None
    auth_provider: AuthProvider
    role: Role
    admin_role: Literal["super_admin", "reviewer", "read_only"] | None = None
    payday_day_of_month: int | None = None
    expected_salary_amount: int | None = None


class UpdateProfileRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    email: str | None = Field(default=None, min_length=3, max_length=255)
    payday_day_of_month: int | None = Field(default=None, ge=1, le=31)
    expected_salary_amount: int | None = Field(default=None, gt=0)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6, max_length=200)


class ForgotPasswordRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=255, description="Email")


class ResetPasswordRequest(BaseModel):
    challenge_id: int
    code: str = Field(..., pattern=r"^\d{6}$")
    new_password: str = Field(..., min_length=6, max_length=200)


class GoogleRegistrationRequest(BaseModel):
    credential: str = Field(..., min_length=20)


class EmailOtpRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=255)
    email: str = Field(..., min_length=3, max_length=255, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(..., min_length=6, max_length=200)


class OtpVerifyRequest(BaseModel):
    challenge_id: int
    code: str = Field(..., pattern=r"^\d{6}$")


class OtpChallengeOut(BaseModel):
    challenge_id: int
    destination_hint: str
    expires_in_seconds: int
    debug_otp: str | None = None


# ---- Admin ----


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str | None
    role: Role
    admin_role: Literal["super_admin", "reviewer", "read_only"] | None = None
    status: AccountStatus
    created_at: datetime
    tier: SubscriptionTier = SubscriptionTier.free
    # Set when the user has a pending self-service upgrade request (see
    # SubscriptionUpgradeRequest) — surfaced so admin can see who's actually asking
    # before picking a tier in the same dropdown that grants it.
    pending_upgrade_request_tier: SubscriptionTier | None = None


class AdminUserStatusUpdate(BaseModel):
    status: AccountStatus


class AdminUserAccessUpdate(BaseModel):
    role: Role
    admin_role: Literal["super_admin", "reviewer", "read_only"] | None = None


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    tier: SubscriptionTier
    status: SubscriptionStatus
    billing_cycle: BillingCycle = BillingCycle.monthly
    current_period_end: date | None = None
    # Real-time quota usage, computed the same way the enforcement in
    # src/services/quota.py computes it — None for whichever fields don't apply to this
    # tier (e.g. a Free user has no monthly chat cap, a non-Pro user has no voice cap).
    # Only GET /subscription (the caller's own plan) fills these in; the admin
    # tier-update endpoint returns the bare Subscription row with all of these null.
    chat_used_today: int | None = None
    chat_limit_today: int | None = None
    chat_used_this_month: int | None = None
    chat_limit_this_month: int | None = None
    voice_minutes_used_this_month: float | None = None
    voice_minutes_limit_this_month: int | None = None
    # Set when the caller has a pending self-service upgrade request awaiting an admin.
    pending_upgrade_request_tier: SubscriptionTier | None = None


class SubscriptionUpgradeRequestIn(BaseModel):
    tier: SubscriptionTier
    # Ignored for tier=free (nothing to bill). Determines current_period_end: today
    # +30 days for monthly, +365 days for yearly — see request_subscription_upgrade.
    billing_cycle: BillingCycle = BillingCycle.monthly


class AdminSubscriptionUpdate(BaseModel):
    tier: SubscriptionTier
    billing_cycle: BillingCycle = BillingCycle.monthly
    # None -> server picks a sensible default (no expiry tracking for free, ~10 years
    # out for a manually granted paid tier — there's no real billing cycle to expire
    # against yet, unlike the self-service endpoint which times it off billing_cycle).
    # Set explicitly only when testing an expiry-specific scenario.
    current_period_end: date | None = None


class AgentLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    request_id: str | None = None
    request_type: str
    model: str
    prompt_version: str | None = None
    agent_version: str | None = None
    tool_calls: str | None
    tokens: int | None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost_usd: float | None = None
    latency_ms: int | None
    status: AgentStatus
    error_message: str | None
    flagged_injection: bool = False
    injection_patterns: str | None = None
    created_at: datetime


class AgentToolCallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tool_name: str
    duration_ms: int
    success: bool
    error_message: str | None
    created_at: datetime


class AgentLogDetailOut(AgentLogOut):
    user_ref: str | None = Field(default=None, description="Pseudonymous stable reference; never email or raw user data")
    tool_call_details: list[AgentToolCallOut] = Field(default_factory=list)


class ToolStatOut(BaseModel):
    tool_name: str
    call_count: int
    success_count: int
    success_rate: float = Field(..., description="% cuộc gọi thành công, 0-100")
    avg_duration_ms: float


class ChatEnabledOut(BaseModel):
    chat_enabled: bool
    updated_at: datetime | None = None
    updated_by_email: str | None = Field(default=None, description="Admin cuối cùng đã đổi trạng thái, nếu có")
    disabled_reason: str | None = Field(
        default=None,
        description="'manual' nếu admin tự tắt, 'auto:cost_limit' nếu circuit breaker chi phí tự tắt, "
        "None khi đang bật",
    )


class ChatEnabledUpdate(BaseModel):
    chat_enabled: bool


class CostCircuitBreakerOut(BaseModel):
    limit_usd: float | None = Field(default=None, description="None khi chưa cấu hình — circuit breaker tắt")
    daily_cost_usd: float = Field(description="Chi phí AI thật đã phát sinh hôm nay, để so sánh trực tiếp")


class CostCircuitBreakerUpdate(BaseModel):
    limit_usd: float | None = Field(default=None, ge=0.0, description="None để tắt hẳn circuit breaker")


class AlertHistoryOut(BaseModel):
    id: int
    key: str
    label: str
    event: Literal["fired", "cleared"]
    status: str
    value: float | None
    threshold: float | None
    unit: str | None
    message: str
    created_at: datetime


class AdminAuditLogOut(BaseModel):
    id: int
    user_id: int | None
    user_email: str | None
    actor_user_id: int | None = None
    actor_email: str | None = None
    action: str
    old_value: str | None
    new_value: str | None
    source: str
    approval: ApprovalStatus
    result: str
    review_notes: str | None = None
    created_at: datetime


class ReviewCategoryOut(BaseModel):
    id: int
    name: str
    icon: str
    type: TxType


class ReviewQueueItemOut(BaseModel):
    id: int
    user_ref: str
    tx_date: date
    description_masked: str
    type: TxType
    amount: int
    source: TxSource
    classification_confidence: float | None
    current_category_id: int | None
    created_at: datetime


class ReviewQueueOut(BaseModel):
    items: list[ReviewQueueItemOut]
    categories: list[ReviewCategoryOut]


class ReviewDecisionRequest(BaseModel):
    category_id: int
    notes: str = Field(..., min_length=3, max_length=500)


class OpsAlertOut(BaseModel):
    key: str
    label: str
    status: Literal["normal", "warning", "critical", "unknown"]
    value: float | int | None
    threshold: float | int | None
    unit: str
    message: str


class OpsStatusOut(BaseModel):
    alerts: list[OpsAlertOut]
    active_count: int
    email_configured: bool
    checked_at: datetime


class AgentCallsByDay(BaseModel):
    day: str
    calls: int
    errors: int
    cost_usd: float = 0.0


class AdminStatsOut(BaseModel):
    total_users: int
    total_transactions: int
    total_agent_calls: int
    agent_calls_today: int
    tool_success_rate: float
    # All four computed over settings.latency_window_minutes (default 30, not all-time
    # history) — a real recent spike must not get diluted into invisibility by months
    # of past-fine calls.
    avg_latency_ms: float | None
    latency_p50_ms: int | None = Field(default=None, description="Latency trung vị")
    latency_p95_ms: int | None = None
    latency_p99_ms: int | None = None
    error_rate: float = Field(
        ...,
        description="% lỗi trên TOÀN BỘ agent_logs từ trước tới nay — khác với ops-status's "
        "error_rate_spike, vốn chỉ tính trên vài lần gọi gần nhất để bắt sự cố mới phát sinh",
    )
    calls_by_day: list[AgentCallsByDay]
    errors_by_category_today: dict[str, int] = Field(
        default_factory=dict,
        description="Số lỗi hôm nay theo loại (rate_limit/timeout/auth/provider_unavailable/"
        "provider_error/orchestration_loop/other) — xem src/services/llm.py's "
        "classify_llm_error và routes.py's GraphRecursionError handling",
    )
    api_status: str
    ai_model_status: str
    circuit_state: str = Field(
        default="closed",
        description="closed (bình thường) / open (đang chặn request, provider lỗi liên tục) / "
        "half_open (đang thử lại 1 request) — xem src/services/circuit_breaker.py",
    )
    ai_model_name: str
    database_status: str
    cost_today_usd: float | None = Field(default=None, description="None nếu model hiện tại chưa có giá trong bảng giá")
    cost_total_usd: float | None = None
    feedback_up: int = 0
    feedback_down: int = 0
    feedback_rate: float = Field(default=0.0, description="% tin nhắn AI được đánh giá (up hoặc down), 0-100")


class ProposalTypeCount(BaseModel):
    type: str
    count: int


class UserMetricsPoint(BaseModel):
    day: str
    new_users: int
    active_users: int = Field(description="Số user riêng biệt có ít nhất 1 giao dịch hoặc tin nhắn chat trong ngày")


class UserMetricsOut(BaseModel):
    daily: list[UserMetricsPoint]
    total_users: int
    active_7d: int
    active_30d: int
    inactive_users: int = Field(description="Đã đăng ký nhưng chưa từng có giao dịch hay tin nhắn chat nào")


class FeatureUsageItem(BaseModel):
    feature: str
    count: int


class FeatureUsageOut(BaseModel):
    items: list[FeatureUsageItem]


class RevenuePlanBreakdown(BaseModel):
    plan: str
    subscribers: int
    price: int
    revenue: int


class RevenuePeriodPoint(BaseModel):
    period: str
    subscriptions: int
    revenue: int


class RevenueSubscriberOut(BaseModel):
    user_id: int
    full_name: str
    email_masked: str | None
    plan: str
    price: int
    subscribed_since: str = Field(description="YYYY-MM-DD — mô phỏng, không phải ngày thanh toán thật")


class RevenueMockOut(BaseModel):
    is_mock: bool = Field(
        default=True,
        description="Luôn true — app chưa có hệ thống thanh toán thật; các user dưới đây là user THẬT, "
        "nhưng việc họ có trả phí gói nào là mô phỏng (seeded theo user_id), không phải giao dịch thật",
    )
    total_revenue: int
    total_subscriptions: int
    by_plan: list[RevenuePlanBreakdown]
    by_period: list[RevenuePeriodPoint]
    subscribers: list[RevenueSubscriberOut]


class ToolFailureSample(BaseModel):
    tool_name: str
    error_message: str = Field(..., description="Đã cắt ngắn — chỉ là exception nội bộ, không phải dữ liệu người dùng")
    error_category: str | None = Field(
        default=None,
        description="schema_mismatch/db_unavailable/db_error/tool_error, None nếu không nhận diện được loại — "
        "xem src/services/tool_tracking.py's classify_tool_error",
    )
    created_at: datetime


class ToolHealthTrendDay(BaseModel):
    day: str
    calls: int
    failures: int


class RagZeroResultQuery(BaseModel):
    tool_name: str
    query: str
    created_at: datetime


class RagToolBreakdown(BaseModel):
    """search_knowledge and research_web fail for different reasons — a local-KB miss
    is a content gap to fix by writing a doc, a web-search miss is a sourcing/API/quota
    issue — so admin needs these split apart, not just one combined rate."""

    tool_name: str
    query_count: int
    zero_result_count: int
    zero_result_rate: float


class FeedbackTrendDay(BaseModel):
    day: str
    up: int
    down: int


class AiOversightOut(BaseModel):
    """Powers the admin 'Giám sát AI' page — deliberately all aggregate counts/rates,
    never a browsable list of individual users' transaction content (see
    ARCHITECTURE.md Security section on why /admin/categories and admin's proposal
    bypass were removed)."""

    # Auto-classification oversight (src/services/categorization.py call sites)
    needs_review_count: int = Field(..., description="Giao dịch classification_status=needs_review, chưa có danh mục")
    classified_count: int = Field(..., description="Giao dịch đã được AI tự phân loại và áp dụng (đủ tin cậy)")
    classification_avg_confidence: float | None = Field(
        default=None, description="Độ tin cậy trung bình (0-1) trên mọi lần AI gợi ý danh mục có ghi nhận"
    )
    needs_review_by_source: list[ProposalTypeCount] = Field(
        default_factory=list, description="Phân bổ needs_review theo nguồn giao dịch (sepay/ai_agent/...)"
    )

    # HITL proposal trust — all-time, since volume is low enough that a time window
    # would just be noisy.
    proposals_total: int
    proposals_approved: int
    proposals_rejected: int
    proposals_pending: int
    approval_rate: float | None = Field(
        default=None, description="approved / (approved + rejected), %; None nếu chưa có đề xuất nào được quyết định"
    )
    proposals_by_type: list[ProposalTypeCount] = Field(default_factory=list)

    # Tool health
    tool_health_trend: list[ToolHealthTrendDay] = Field(default_factory=list, description="7 ngày gần nhất, gộp mọi tool")
    top_failing_tools: list[ToolStatOut] = Field(default_factory=list, description="Tối đa 5 tool có nhiều lỗi nhất")
    slowest_tools: list[ToolStatOut] = Field(
        default_factory=list, description="Tối đa 5 tool có latency trung bình cao nhất, mọi tool (không chỉ tool lỗi)"
    )
    recent_tool_failures: list[ToolFailureSample] = Field(default_factory=list, description="Tối đa 10 lỗi gần nhất")

    # Feedback trend
    feedback_trend: list[FeedbackTrendDay] = Field(default_factory=list, description="7 ngày gần nhất")

    # Cost as a product lever
    month_to_date_cost_usd: float | None = None
    projected_month_cost_usd: float | None = Field(
        default=None, description="Ngoại suy tuyến tính từ chi phí tính đến hôm nay — không phải cam kết"
    )

    # RAG (search_knowledge + research_web) effectiveness — all-time, same low-volume
    # reasoning as proposals above. Both tools fail soft, so tool-call success alone
    # can't tell "found nothing relevant" apart from "didn't crash"; these fields can.
    rag_query_count: int = Field(default=0, description="Tổng số lần gọi search_knowledge + research_web")
    rag_zero_result_count: int = Field(default=0, description="Số lần không tìm thấy kết quả nào, cả hai tool cộng lại")
    rag_zero_result_rate: float | None = Field(
        default=None, description="% lần gọi không tìm thấy kết quả, 0-100; None nếu chưa có lần gọi nào"
    )
    rag_by_tool: list[RagToolBreakdown] = Field(
        default_factory=list,
        description="Tách theo tool — local RAG và web research lỗi vì lý do khác nhau nên cần xem riêng",
    )
    rag_top_cited_docs: list[ProposalTypeCount] = Field(
        default_factory=list,
        description="Tối đa 5 tài liệu nội bộ (search_knowledge) được trích dẫn nhiều nhất (type=tiêu đề, count=số lần)",
    )
    rag_never_cited_docs: list[str] = Field(
        default_factory=list,
        description="Tài liệu trong knowledge_base/ chưa từng được search_knowledge trích dẫn — dấu hiệu nội dung không khớp câu hỏi thật",
    )
    rag_recent_zero_result_queries: list[RagZeroResultQuery] = Field(
        default_factory=list,
        description="Tối đa 10 câu hỏi gần nhất (cả hai tool) không tìm thấy kết quả — gợi ý nội dung cần bổ sung hoặc sự cố cần kiểm tra",
    )


class DemoDataStatus(BaseModel):
    seeded: bool
    users: int
    transactions: int
    budgets: int
    goals: int
    stale: bool = False


class DemoDataResult(BaseModel):
    users: int
    categories: int
    transactions: int
    budgets: int
    goals: int
    already_seeded: bool
    mock_users_seeded: int = 0
    mock_transactions: int = 0


# ---- Notifications ----


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: NotificationType
    title: str
    body: str
    severity: NotificationSeverity
    ref_type: str
    ref_id: int | None
    read_at: datetime | None
    created_at: datetime


# ---- CSV Import ----


class CsvImportRow(BaseModel):
    row_number: int
    tx_date: date | None
    tx_time: time | None = Field(default=None, description="Giờ giao dịch thật nếu file nguồn có ghi — None nếu chỉ có ngày")
    description: str | None
    type: TxType | None
    amount: int | None
    category_name: str | None
    matched_category_id: int | None
    suggested_category_id: int | None = None
    suggestion_confidence: float | None = None
    suggested_merchant: str | None = None
    note: str | None
    valid: bool
    error: str | None


class CsvImportPreview(BaseModel):
    total: int
    valid_count: int
    invalid_count: int
    rows: list[CsvImportRow]


class CsvImportConfirmRow(BaseModel):
    tx_date: date
    tx_time: time | None = None
    description: str = Field(..., min_length=1, max_length=500)
    type: TxType
    amount: int
    category_id: int | None = None
    note: str | None = None
    merchant: str | None = Field(default=None, max_length=120)


class CsvImportConfirmRequest(BaseModel):
    rows: list[CsvImportConfirmRow] = Field(..., min_length=1, max_length=1000)


class CsvImportResult(BaseModel):
    imported: int
    recurring_detected: int = Field(
        default=0, description="Số mẫu giao dịch định kỳ mới phát hiện sau lần import này, chờ người dùng xác nhận"
    )


# ---- Recurring transactions ----


class RecurringTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    description: str
    category_id: int | None
    type: TxType
    amount: int
    frequency: RecurringFrequency
    occurrence_count: int
    last_transaction_date: date
    next_expected_date: date
    status: RecurringStatus
    created_at: datetime


# ---- OCR receipt scan ----


class OcrScanResult(BaseModel):
    is_receipt: bool = Field(description="false nếu ảnh tải lên không phải hóa đơn — frontend chặn không cho lưu")
    description: str
    tx_date: date | None
    amount: int | None
    type: TxType
    suggested_category_id: int | None
    suggested_category_name: str | None
    confidence: float


class ChatLogTurnRequest(BaseModel):
    session_id: int | None = Field(
        default=None, description="Phiên đang tiếp tục — None để tiếp tục phiên gần nhất hoặc tạo mới"
    )
    user_content: str = Field(..., min_length=1, max_length=5000)
    ai_content: str = Field(..., min_length=1, max_length=5000)
    # At most one of these — the OCR/CSV-import preview result this turn showed, so
    # reloading the chat can show the same recap card instead of just the surrounding
    # text (see ChatMessageOut.ocr_result/csv_preview and src/api/routes.py's
    # _WIDGET_MODEL_BY_KIND). Rendered read-only on reload (frontend's `historical`
    # flag) — this endpoint has no way to know whether the card was already acted on
    # before the reload, so it must never come back editable/save-able a second time.
    ocr_result: OcrScanResult | None = None
    csv_preview: CsvImportPreview | None = None
    # URL from POST /chat/upload-image, if the user attached a picture — stored on the
    # USER message (see ChatMessage.image_url) so the photo itself, not just a raw
    # filename, reappears after a reload or switching sessions and back.
    image_url: str | None = None


class OcrConfirmRequest(BaseModel):
    tx_date: date
    description: str = Field(..., min_length=1, max_length=500)
    type: TxType
    amount: int = Field(..., gt=0)
    category_id: int | None = None
    note: str | None = None


# ---- AI usage (per-user) ----


class UsageByDay(BaseModel):
    day: str
    calls: int
    tokens: int


class UsageSummaryOut(BaseModel):
    period: str = Field(..., description='Tháng đang tính, "YYYY-MM"')
    model_name: str
    calls_this_month: int
    tokens_this_month: int
    prompt_tokens_this_month: int
    cached_tokens_this_month: int
    calls_total: int
    tokens_total: int
    # None only when cost isn't computable for every log this period (e.g. an unpriced
    # model) — never a guessed/partial sum silently passed off as the real total.
    cost_usd_this_month: float | None
    cost_usd_total: float | None
    success_rate_this_month: float
    avg_latency_ms_this_month: float | None
    by_day: list[UsageByDay] = Field(..., description="Từng ngày trong tháng, từ ngày 1 tới hôm nay")


# ChatMessageOut.ocr_result/csv_preview are string forward refs (OcrScanResult and
# CsvImportPreview are both defined further down the file) — resolve them now that
# every class in the module has been declared.
ChatMessageOut.model_rebuild()
