import json
import logging
import re
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agents.graph import VIETNAM_TIMEZONE, get_agent, is_pure_smalltalk
from src.config import get_settings
from src.db.base import get_db
from src.db.models import (
    AgentLog,
    AgentStatus,
    AgentToolCall,
    AuditLog,
    Category,
    ChatMessage,
    ChatRole,
    ChatSession,
    RagQueryLog,
    Transaction,
    TxType,
    User,
    UserMemory,
)
from src.models.schemas import (
    BudgetCard,
    ChartData,
    ChartPoint,
    ChatLogTurnRequest,
    ChatLogTurnResponse,
    ChatMessageFeedbackRequest,
    ChatMessageOut,
    ChatRequest,
    ChatResponse,
    ChatSessionOut,
    CsvImportPreview,
    DashboardSummary,
    GoalSimulation,
    OcrScanResult,
    ProposalRef,
    SpendingPersonality,
    TopExpenseCompare,
    TransactionDetail,
    TransactionListData,
    TransactionListItem,
    UserInputRequest,
    WebCitation,
)
from src.services.analytics import income_expense_totals
from src.services.auth import get_current_user
from src.services.circuit_breaker import (
    CircuitState,
    circuit_state,
    record_failure,
    record_success,
    should_allow_request,
)
from src.services.cost import compute_cost_usd
from src.services.injection_detection import detect_injection_patterns
from src.services.llm import (
    classify_llm_error,
    fallback_llm_configured,
    llm_api_key_configured,
    resolved_fallback_model_name,
    resolved_llm_model_name,
)
from src.services.period import (
    has_comparison_wording,
    has_extremum_wording,
    has_two_named_months,
    infer_comparison_month_period,
    infer_day_range_from_text,
    infer_top_expense_period,
    is_advice_seeking_query,
    is_this_vs_last_month_comparison,
    is_top_single_expense_query,
    period_bounds,
    shift_period,
    wants_smallest_expense,
)
from src.services.pii import mask_pii
from src.services.quota import check_chat_quota, should_force_fallback_for_free_tier
from src.services.request_context import request_id_var
from src.services.system_settings import (
    CHAT_DISABLED_REASON_COST_LIMIT,
    CHAT_DISABLED_REASON_MANUAL,
    get_chat_disabled_reason,
)
from src.services.tool_tracking import ToolCallTracker

logger = logging.getLogger(__name__)

router = APIRouter()

# How many prior turns (user + AI messages combined) to feed back to the agent as
# context — bounds token usage as one thread's conversation grows indefinitely.
MAX_HISTORY_MESSAGES = 20


def _extract_text(content: str | list) -> str:
    """Gemini (and other multimodal-capable models) may return content as a list of
    typed parts (e.g. [{"type": "text", "text": "..."}]) instead of a plain string."""
    if isinstance(content, str):
        return content
    parts = []
    for part in content:
        if isinstance(part, str):
            parts.append(part)
        elif isinstance(part, dict) and part.get("type") == "text":
            parts.append(part.get("text", ""))
    return "".join(parts)


def _extract_proposal_ids(tool_trace: list[str]) -> list[int]:
    """propose_* tools embed 'đề xuất #<id>' in their return text — pull those ids out
    so the frontend knows a new pending HITL proposal exists without a separate query."""
    ids = []
    for line in tool_trace:
        for match in re.finditer(r"đề xuất #(\d+)", line):
            ids.append(int(match.group(1)))
    return ids


def _extract_user_input_request(messages: list) -> UserInputRequest | None:
    """If the agent called request_user_input this turn, read the args straight off
    the tool call (not the tool's return text) so the frontend can render a real
    interactive widget instead of the model's own free-text phrasing."""
    for m in messages:
        if isinstance(m, AIMessage) and m.tool_calls:
            for tc in m.tool_calls:
                if tc["name"] == "request_user_input":
                    return UserInputRequest(
                        input_type=tc["args"].get("input_type", "date"),
                        prompt=tc["args"].get("prompt", ""),
                        options=tc["args"].get("options"),
                    )
    return None


_CHART_TOOL_NAMES = {
    "chart_spending_by_category", "chart_income_vs_expense", "chart_period_comparison",
    "chart_goal_progress", "chart_category_over_time", "chart_spending_by_day",
    "contribute_to_goal",
}


def _extract_chart_data(messages: list) -> ChartData | None:
    """If the agent called one of the chart_* tools this turn, read the real numbers off
    the ToolMessage's artifact — computed server-side straight from the DB — rather than
    anything the model said, so the chart the frontend draws can't drift from reality."""
    for m in messages:
        if isinstance(m, ToolMessage) and m.name in _CHART_TOOL_NAMES and m.artifact:
            return ChartData(**m.artifact)
    return None


def _format_chart_summary(chart: ChartData) -> str:
    """Same shape as the summary string the chart_* tools already put in their own
    ToolMessage content — reused here so a chart re-quoted from the client (via
    chart_context, see `_chart_analysis_messages`) grounds the model in numbers
    formatted exactly the way it already trusts.

    Every percentage the model might want to quote (pie share of total, expense as a
    share of income, goal completion) is computed here and handed over pre-formatted —
    live-tested asking the model to derive a pie share itself instead, and across
    otherwise-correct output it silently miscalculated one category's share (29% quoted
    for a value that was actually 38% of the total). This project keeps arithmetic in
    code for exactly this reason (see finance-agent spec: HITL + code-tool-only math) —
    the model's job here is to narrate numbers, not compute them."""
    total = sum(p.value or 0 for p in chart.data) if chart.chart_type == "pie" else 0
    parts = []
    for p in chart.data:
        if p.income is not None or p.expense is not None:
            income, expense = p.income or 0, p.expense or 0
            pct = f", chi tiêu bằng {round(expense / income * 100)}% thu nhập" if income > 0 else ""
            parts.append(f"{p.label}: thu {income:,}đ, chi {expense:,}đ{pct}")
        elif p.target is not None:
            pct = f" ({round((p.value or 0) / p.target * 100)}% mục tiêu)" if p.target > 0 else ""
            parts.append(f"{p.label}: {p.value or 0:,}đ/{p.target:,}đ{pct}")
        elif total > 0:
            parts.append(f"{p.label}: {p.value or 0:,}đ ({round((p.value or 0) / total * 100)}%)")
        else:
            parts.append(f"{p.label}: {p.value or 0:,}đ")
    return "; ".join(parts)


def _chart_analysis_messages(chart: ChartData) -> list[SystemMessage]:
    """Per-turn override for the 'Hỏi AI phân tích biểu đồ này' button — placed as its
    own SystemMessage right next to the user's turn (same trick as voice_mode_messages
    below) instead of folded into graph.py's big SYSTEM_PROMPT.

    This exists because the prompt-only version of this rule (an exception clause
    inside graph.py's QUY TẮC BIỂU ĐỒ) was live-tested against gpt-4o-mini and reliably
    lost to that same prompt's own repeated 'chỉ nhận xét ngắn gọn, không liệt kê lại số
    liệu' instructions — the model called the right chart tool again but then emitted a
    truncated one-line teaser ending in ':' instead of the requested analysis, byte-for-
    byte identical across multiple prompt rewrites and fresh server restarts. Handing the
    exact numbers to the model directly (so it never needs to call a chart tool this
    turn, sidestepping that instruction entirely) plus scoping the override to a single
    throwaway message right before the human turn — rather than a paragraph buried in an
    800-line system prompt the model has to recall from a comparatively distant, less
    salient position — was the version that actually worked in live testing."""
    return [
        SystemMessage(
            content=(
                f"Người dùng vừa bấm nút 'Hỏi AI phân tích biểu đồ này' trên biểu đồ '{chart.title}' "
                f"đang hiển thị trên màn hình. Dữ liệu chính xác của biểu đồ đó (tỉ lệ % đã tính sẵn, "
                f"trích dẫn lại nguyên văn — KHÔNG tự tính lại phần trăm khác): {_format_chart_summary(chart)}. "
                "Đây là yêu cầu phân tích chủ động của người dùng cho ĐÚNG lượt này — quy tắc 'chỉ nhận xét "
                "ngắn gọn, không liệt kê lại số liệu' KHÔNG áp dụng ở đây. Viết một đoạn phân tích 2-4 câu "
                "bằng tiếng Việt, trích dẫn số liệu cụ thể (số tiền, tỉ lệ % lấy đúng từ dữ liệu trên) và "
                "so sánh giữa các mục/kỳ, dựa đúng vào dữ liệu vừa nêu — KHÔNG gọi lại bất kỳ tool biểu đồ/"
                "widget nào vì dữ liệu đã "
                "có sẵn ở đây rồi, KHÔNG hỏi lại người dùng muốn xem biểu đồ nào."
            )
        )
    ]


def _extract_dashboard_data(messages: list) -> DashboardSummary | None:
    """If the agent called request_dashboard_summary this turn, read the numbers off the
    ToolMessage's artifact — computed server-side straight from the DB — same as charts."""
    for m in messages:
        if isinstance(m, ToolMessage) and m.name == "request_dashboard_summary" and m.artifact:
            return DashboardSummary(**m.artifact)
    return None


_BUDGET_CARD_TOOL_NAMES = {"request_budget_card", "create_or_update_budget"}


def _extract_budget_card(messages: list) -> BudgetCard | None:
    """If the agent called request_budget_card (read-only) or create_or_update_budget
    (applies immediately, no HITL, category-specific or overall) this turn, read the
    numbers off the ToolMessage's artifact — computed server-side straight from the DB,
    same as charts."""
    for m in messages:
        if isinstance(m, ToolMessage) and m.name in _BUDGET_CARD_TOOL_NAMES and m.artifact:
            return BudgetCard(**m.artifact)
    return None


def _extract_goal_simulation(messages: list) -> GoalSimulation | None:
    """If the agent called simulate_scenario this turn, read the projection off the
    ToolMessage's artifact — computed server-side straight from the DB, same as charts."""
    for m in messages:
        if isinstance(m, ToolMessage) and m.name == "simulate_scenario" and m.artifact:
            return GoalSimulation(**m.artifact)
    return None


def _extract_transaction_list(messages: list) -> TransactionListData | None:
    """If the agent called get_transactions this turn, read the rows off the
    ToolMessage's artifact — computed server-side straight from the DB, same as charts."""
    for m in messages:
        if isinstance(m, ToolMessage) and m.name == "get_transactions" and m.artifact:
            return TransactionListData(**m.artifact)
    return None


def _extract_transaction_detail(messages: list) -> TransactionDetail | None:
    """If the agent called get_transaction_detail this turn, read the fields off the
    ToolMessage's artifact — computed server-side straight from the DB, same as charts."""
    for m in messages:
        if isinstance(m, ToolMessage) and m.name == "get_transaction_detail" and m.artifact:
            return TransactionDetail(**m.artifact)
    return None


def _extract_spending_personality(messages: list) -> SpendingPersonality | None:
    """If the agent called analyze_spending_personality this turn, read the numbers off
    the ToolMessage's artifact — computed server-side straight from the DB, same as
    charts."""
    for m in messages:
        if isinstance(m, ToolMessage) and m.name == "analyze_spending_personality" and m.artifact:
            return SpendingPersonality(**m.artifact)
    return None


def _pick_single_widget(
    transaction_detail: TransactionDetail | None,
    transaction_list: TransactionListData | None,
    budget_card: BudgetCard | None,
    chart_data: ChartData | None,
    goal_simulation: GoalSimulation | None,
    dashboard_data: DashboardSummary | None,
    spending_personality: SpendingPersonality | None,
) -> tuple[
    TransactionDetail | None, TransactionListData | None, BudgetCard | None,
    ChartData | None, GoalSimulation | None, DashboardSummary | None, SpendingPersonality | None,
]:
    """A single ReAct turn can legally call more than one visualization tool (e.g. an
    ambiguous 'so sánh' question triggering both `request_chart` and
    `request_dashboard_summary`) — the prompt asks the model not to, but nothing
    enforces it. Left alone, the frontend stacks every non-null widget in the same
    message bubble, which reads as a rendering bug ("2 kết quả cùng lúc"). Keep only the
    most specific one, in priority order, and drop the rest before they ever reach the
    frontend — this is the single source of truth for "at most one widget per turn"."""
    widgets = (
        transaction_detail, transaction_list, budget_card, chart_data, goal_simulation, dashboard_data,
        spending_personality,
    )
    keep = next((w for w in widgets if w is not None), None)
    return tuple(w if w is keep else None for w in widgets)  # type: ignore[return-value]


# Keys match the ChatResponse/ChatMessageOut field names — used both to pick which one
# (of at most one, per _pick_single_widget) to persist, and to know which Pydantic model
# to rebuild it with on the read path.
_WIDGET_MODEL_BY_KIND: dict[str, type[BaseModel]] = {
    "chart_data": ChartData,
    "dashboard_data": DashboardSummary,
    "budget_card": BudgetCard,
    "goal_simulation": GoalSimulation,
    "transaction_list": TransactionListData,
    "transaction_detail": TransactionDetail,
    "top_expense_compare": TopExpenseCompare,
    "spending_personality": SpendingPersonality,
    "ocr_result": OcrScanResult,
    "csv_preview": CsvImportPreview,
}


def _serialize_widget(
    chart_data: ChartData | None,
    dashboard_data: DashboardSummary | None,
    budget_card: BudgetCard | None,
    goal_simulation: GoalSimulation | None,
    transaction_list: TransactionListData | None,
    transaction_detail: TransactionDetail | None,
    top_expense_compare: TopExpenseCompare | None,
    spending_personality: SpendingPersonality | None,
) -> str | None:
    """Encode whichever ONE widget this turn produced (see _pick_single_widget) as
    ChatMessage.widget_json, so reloading chat history can show it again instead of
    only the message text surviving — otherwise every chart/dashboard/list a user saw
    disappears the moment they refresh the page or navigate back to Finmate AI."""
    widgets = {
        "top_expense_compare": top_expense_compare,
        "chart_data": chart_data,
        "dashboard_data": dashboard_data,
        "budget_card": budget_card,
        "goal_simulation": goal_simulation,
        "transaction_list": transaction_list,
        "transaction_detail": transaction_detail,
        "spending_personality": spending_personality,
    }
    for kind, value in widgets.items():
        if value is not None:
            return json.dumps({"kind": kind, "data": value.model_dump(mode="json")})
    return None


def _deserialize_widget(widget_json: str | None) -> dict:
    """Inverse of _serialize_widget — kwargs to spread into ChatMessageOut (e.g.
    {"chart_data": ChartData(...)}), or {} when the message never had a widget or the
    stored JSON is somehow unreadable (never fails the whole history request over one
    bad row)."""
    if not widget_json:
        return {}
    try:
        payload = json.loads(widget_json)
        model = _WIDGET_MODEL_BY_KIND[payload["kind"]]
        return {payload["kind"]: model(**payload["data"])}
    except Exception:
        logger.warning("Failed to deserialize stored chat widget_json", exc_info=True)
        return {}


def _deserialize_citations(citations_json: str | None) -> list[WebCitation]:
    """Inverse of the citations_json write in the /chat handler — [] when the message
    cited nothing, or the stored JSON is somehow unreadable (never fails the whole
    history request over one bad row)."""
    if not citations_json:
        return []
    try:
        return [WebCitation(**c) for c in json.loads(citations_json)]
    except Exception:
        logger.warning("Failed to deserialize stored chat citations_json", exc_info=True)
        return []


def _infer_tx_type_from_text(text: str) -> TxType | None:
    """Best-effort: if the user's own message says 'chi tiêu'/'chi phí' (spending)
    without also saying 'thu nhập' (income), they want expenses only — and vice versa.
    Ambiguous or unspecified wording (e.g. 'giao dịch', 'thu chi') returns None, meaning
    show both — same reasoning as `infer_day_range_from_text`, just for transaction
    type instead of date range."""
    lowered = text.lower()
    wants_chi = "chi tiêu" in lowered or "chi phí" in lowered
    wants_thu = "thu nhập" in lowered
    if wants_chi and not wants_thu:
        return TxType.chi
    if wants_thu and not wants_chi:
        return TxType.thu
    return None


# "lớn hơn 500k", "trên 1 triệu", "dưới 200 nghìn", "ít hơn 500.000đ" — comparison word
# + number + optional Vietnamese magnitude unit.
_AMOUNT_THRESHOLD_RE = re.compile(
    r"(lớn hơn|nhỏ hơn|vượt quá|trên|dưới|ít hơn)\s+(\d+(?:[.,]\d+)?)\s*(k|nghìn|ngàn|triệu|tr)?",
    re.IGNORECASE,
)
_AMOUNT_UNIT_MULTIPLIER = {"k": 1_000, "nghìn": 1_000, "ngàn": 1_000, "triệu": 1_000_000, "tr": 1_000_000}
_AMOUNT_COMPARISON_WORDS = {
    "lớn hơn": ">", "trên": ">", "vượt quá": ">",
    "nhỏ hơn": "<", "dưới": "<", "ít hơn": "<",
}


def _infer_amount_threshold_from_text(text: str) -> tuple[str, int] | None:
    """Best-effort extraction of an amount threshold like '> 500,000đ' from phrasing
    such as 'chi tiêu nào lớn hơn 500k', 'giao dịch trên 1 triệu' — same
    deterministic-backstop reasoning as `infer_day_range_from_text`/
    `_infer_tx_type_from_text`, just for a numeric threshold instead of a date range or
    transaction type. Returns (">"|"<", amount_in_đồng), or None when the phrasing
    isn't present."""
    match = _AMOUNT_THRESHOLD_RE.search(text.lower())
    if not match:
        return None
    comparison = _AMOUNT_COMPARISON_WORDS[match.group(1)]
    unit = (match.group(3) or "").lower()
    if unit:
        # A unit word implies "." is a genuine decimal point ("1.5 triệu" = 1,500,000).
        try:
            amount = round(float(match.group(2).replace(",", ".")) * _AMOUNT_UNIT_MULTIPLIER[unit])
        except ValueError:
            return None
    else:
        # No unit — the digits are already the full đồng amount, and "."/"," are
        # thousands separators (matching src/services/csv_import.py's _parse_amount
        # convention), not decimals: "500.000" means 500,000, not 500.
        try:
            amount = int(match.group(2).replace(".", "").replace(",", ""))
        except ValueError:
            return None
    return comparison, amount


def _matches_amount_threshold(amount: int, threshold: tuple[str, int] | None) -> bool:
    if threshold is None:
        return True
    comparison, value = threshold
    return abs(amount) > value if comparison == ">" else abs(amount) < value


def _correct_transaction_list_range(
    transaction_list: TransactionListData | None, user_message: str
) -> TransactionListData | None:
    """A model can drift on turning a relative day range ("từ ngày 1 đến ngày 15") into
    the right `get_transactions` tool-call arguments — or skip start_date/end_date
    entirely, returning the whole month instead, return both income and expense rows
    when the user only asked about "chi tiêu", or ignore an amount threshold like "lớn
    hơn 500k" entirely. `infer_day_range_from_text` is a deterministic (non-LLM) regex
    match on that one common phrasing, so when it fires, trust it over whatever the
    tool call actually did: narrow the widget's rows down to the range (and
    transaction type / amount threshold, if the wording implies one) the user actually
    asked for, and sort them chronologically (oldest first) so "từ ngày 1 đến 15" reads
    starting at day 1 instead of the tool's own default newest-first order. No-op when
    none of that phrasing is present, or there's no transaction_list widget this turn.

    An amount threshold ("lớn hơn 50k") isn't tied to day-range phrasing at all — a
    plain period-scoped question like "tháng 8 ... lớn hơn 50k" has no day range to
    infer, but `get_transactions` has no amount parameter of its own, so this is the
    only place that threshold ever gets applied. When there's no day range, filter the
    widget's existing rows by amount alone (if one was asked for) without touching
    their order or date bounds."""
    if transaction_list is None:
        return None
    inferred_range = infer_day_range_from_text(user_message, datetime.now(VIETNAM_TIMEZONE).date())
    amount_threshold = _infer_amount_threshold_from_text(user_message)
    if inferred_range is None:
        if amount_threshold is None:
            return transaction_list
        return TransactionListData(transactions=[
            tx for tx in transaction_list.transactions
            if _matches_amount_threshold(tx.amount, amount_threshold)
        ])
    start, end = inferred_range
    tx_type = _infer_tx_type_from_text(user_message)
    filtered = [
        tx for tx in transaction_list.transactions
        if start <= tx.tx_date <= end
        and (tx_type is None or tx.type == tx_type)
        and _matches_amount_threshold(tx.amount, amount_threshold)
    ]
    filtered.sort(key=lambda tx: tx.tx_date)
    return TransactionListData(transactions=filtered)


async def _ensure_transaction_list_for_day_range_query(
    db: AsyncSession, user_id: int, transaction_list: TransactionListData | None,
    has_other_widget: bool, user_message: str,
) -> TransactionListData | None:
    """A day-range spending question ("chi tiêu từ ngày 1 đến 15") should default to a
    paginated transaction table (per product decision — a forced daily_spending chart
    read as harder to scan than a flat table for this specific case) — but the model
    might answer entirely in prose without calling get_transactions at all. When the
    day-range phrasing is present and there's no transaction_list yet this turn, query
    the real rows directly (bypassing the model's tool choice entirely, same approach
    as the chart overrides below) so the table always appears with the exact right
    data regardless of what the model did. No-op whenever a transaction_list already
    exists (still narrowed to the range by `_correct_transaction_list_range` above), a
    DIFFERENT widget already exists this turn (e.g. the user explicitly asked for a
    chart instead — must not stack a table on top of it), or the phrasing doesn't
    match."""
    if transaction_list is not None or has_other_widget:
        return transaction_list
    inferred_range = infer_day_range_from_text(user_message, datetime.now(VIETNAM_TIMEZONE).date())
    if inferred_range is None:
        return None

    start, end = inferred_range
    stmt = (
        select(Transaction, Category.name)
        .outerjoin(Category, Transaction.category_id == Category.id)
        .where(Transaction.user_id == user_id, Transaction.tx_date.between(start, end))
    )
    tx_type = _infer_tx_type_from_text(user_message)
    if tx_type is not None:
        stmt = stmt.where(Transaction.type == tx_type)
    amount_threshold = _infer_amount_threshold_from_text(user_message)
    if amount_threshold is not None:
        comparison, value = amount_threshold
        column = func.abs(Transaction.amount)
        stmt = stmt.where(column > value if comparison == ">" else column < value)
    # Ascending (oldest first) so "từ ngày 1 đến 15" reads starting at day 1, not the
    # newest-first order get_transactions itself defaults to.
    stmt = stmt.order_by(Transaction.tx_date.asc(), Transaction.id.asc())
    rows = (await db.execute(stmt)).all()
    if not rows:
        return None
    return TransactionListData(
        transactions=[
            TransactionListItem(
                code=f"GD{tx.id}", tx_date=tx.tx_date, description=tx.description,
                category_name=cat_name, type=tx.type, amount=tx.amount,
                linked_transaction_id=tx.linked_transaction_id,
            )
            for tx, cat_name in rows
        ]
    )


async def _attach_netted_totals(
    db: AsyncSession, transaction_list: TransactionListData | None
) -> TransactionListData | None:
    """Recomputes the widget's own "Tổng chi"/"Tổng thu" header against linked refunds,
    straight off the FINAL (post-filter) row set — deliberately done here, once, rather
    than inside get_transactions/_ensure_transaction_list_for_day_range_query
    themselves, since transaction_list can still be rebuilt/re-filtered by
    _correct_transaction_list_range or replaced entirely by
    _ensure_transaction_list_for_day_range_query AFTER either of those tools ran; a
    total computed too early would silently go stale. Before this, the frontend summed
    each row's raw amount client-side, which double-counted a refunded purchase as both
    real spend and (if its refund row happened to also be in the list) unrelated new
    income — the same bug class already fixed for budgets/reports, just for this one
    widget. `code` is always "GD{id}" (see every TransactionListItem constructor above),
    so the numeric id is recovered by stripping the prefix rather than a second lookup."""
    if transaction_list is None or not transaction_list.transactions:
        return transaction_list

    chi_ids = [int(tx.code.removeprefix("GD")) for tx in transaction_list.transactions if tx.type == TxType.chi]
    refunded_totals: dict[int, int] = {}
    if chi_ids:
        refund_rows = (
            await db.execute(
                select(Transaction.linked_transaction_id, Transaction.amount).where(
                    Transaction.type == TxType.thu, Transaction.linked_transaction_id.in_(chi_ids)
                )
            )
        ).all()
        for linked_id, amount in refund_rows:
            refunded_totals[linked_id] = refunded_totals.get(linked_id, 0) + amount

    total_chi = 0
    total_thu = 0
    for tx in transaction_list.transactions:
        if tx.type == TxType.chi:
            tx_id = int(tx.code.removeprefix("GD"))
            total_chi += max(abs(tx.amount) - refunded_totals.get(tx_id, 0), 0)
        elif tx.linked_transaction_id is None:
            total_thu += tx.amount

    return transaction_list.model_copy(update={"total_chi_net": total_chi, "total_thu_net": total_thu})


async def _resolve_top_expense_compare_query(
    db: AsyncSession, user_id: int, user_message: str, *, is_followup: bool = False, want_smallest: bool = False,
) -> tuple[TopExpenseCompare | None, str] | None:
    """Fully authoritative deterministic answer for "khoản/giao dịch/chi tiêu nào lớn
    nhất"/"nhỏ nhất" (a single extreme transaction — not a category breakdown, not a
    two-month total). Returns None when `is_top_single_expense_query` doesn't match
    this message (unless `is_followup` says otherwise — see below); otherwise
    (top_expense_compare_or_None, response_text) that the caller MUST use in place of
    whatever the model produced this turn — both the widget AND the response text,
    discarding the model's own tool choice and prose entirely.

    `want_smallest` (computed by the caller via `wants_smallest_expense`/
    `has_extremum_wording`, inheriting the previous turn's direction for a bare
    follow-up that restates neither) picks the smallest transaction instead of the
    biggest — same DB query, just sorted ascending instead of descending.

    This question shape kept getting misrouted even after tightening tool docstrings
    twice: the model reliably reaches for `chart_income_vs_expense` whenever the
    message also contains "so với"/"tháng này"/"tháng trước" (a real, correctly
    computed chart from an actual tool call — not a synthesized backstop one). Since
    this question always has exactly one correct answer, computing it directly from the
    DB and overriding unconditionally is more reliable than continuing to tune a prompt
    the model doesn't reliably follow.

    When the message also has comparison wording (`has_comparison_wording` — "so
    với"/"so sánh", looser than requiring both months named), that other month's top
    transaction is computed too and returned alongside for visual comparison. The
    comparison month is whichever second month the user actually named (e.g. "tháng 8
    so với tháng 10" — via `infer_comparison_month_period`), falling back to the prior
    calendar month only when no second month is named ("so với tháng trước thì tháng
    này chi tiêu nào lớn nhất").

    `is_followup=True` (set by the caller when the PREVIOUS user turn itself matched
    `is_top_single_expense_query`) lets a short continuation like "thế tháng 7 với
    tháng 9 đi" re-trigger this same deterministic path even though it doesn't repeat
    "lớn nhất"/"giao dịch" — without it, that phrasing falls through to the model's own
    free-form answer, which (confirmed live) produces inconsistent formatting: plain
    prose instead of the `top_expense_compare` card, and an incomplete `transaction_list`
    widget holding only one of the two months' data. A follow-up also always implies
    the comparison branch below (naming two months IS the comparison, independent of
    `has_comparison_wording`'s "so với"/"so sánh" substring check)."""
    if not is_followup and not is_top_single_expense_query(user_message):
        return None

    today = datetime.now(VIETNAM_TIMEZONE).date()
    period = infer_top_expense_period(user_message, today)
    tx_type = _infer_tx_type_from_text(user_message) or TxType.chi
    verb = "thu" if tx_type == TxType.thu else "chi"
    extremum_word = "nhỏ nhất" if want_smallest else "lớn nhất"

    async def _top_for_period(p: str) -> tuple[Transaction, str | None] | None:
        start, end = period_bounds(p)
        amount_col = func.abs(Transaction.amount)
        stmt = (
            select(Transaction, Category.name)
            .outerjoin(Category, Transaction.category_id == Category.id)
            .where(
                Transaction.user_id == user_id,
                Transaction.tx_date.between(start, end),
                Transaction.type == tx_type,
            )
            .order_by(amount_col.asc() if want_smallest else amount_col.desc(), Transaction.id.asc())
            .limit(1)
        )
        return (await db.execute(stmt)).first()

    year, month = period.split("-")
    current_label = f"Tháng {int(month)}/{year}"
    current_row = await _top_for_period(period)
    if current_row is None:
        return None, f"Không tìm thấy khoản {verb} nào trong {current_label.lower()}."

    tx, cat_name = current_row
    current_item = TransactionListItem(
        code=f"GD{tx.id}", tx_date=tx.tx_date, description=tx.description,
        category_name=cat_name, type=tx.type, amount=tx.amount,
        linked_transaction_id=tx.linked_transaction_id,
    )

    previous_item: TransactionListItem | None = None
    previous_label: str | None = None
    pct_change: float | None = None
    if is_followup or has_comparison_wording(user_message):
        prev_period = (
            infer_comparison_month_period(user_message, today, period)
            or shift_period(period, -1)
        )
        prev_row = await _top_for_period(prev_period)
        if prev_row is not None:
            ptx, pcat = prev_row
            previous_item = TransactionListItem(
                code=f"GD{ptx.id}", tx_date=ptx.tx_date, description=ptx.description,
                category_name=pcat, type=ptx.type, amount=ptx.amount,
                linked_transaction_id=ptx.linked_transaction_id,
            )
            pyear, pmonth = prev_period.split("-")
            previous_label = f"Tháng {int(pmonth)}/{pyear}"
            if ptx.amount != 0:
                pct_change = round((abs(tx.amount) - abs(ptx.amount)) / abs(ptx.amount) * 100)

    compare = TopExpenseCompare(
        current_label=current_label, current=current_item,
        previous_label=previous_label, previous=previous_item, pct_change=pct_change,
    )

    # Descriptions are free text the user typed — mask PII before it re-enters chat
    # history as this message's stored content (same reasoning as get_transactions).
    current_desc = mask_pii(tx.description)
    if previous_item is not None and previous_label is not None:
        if pct_change is not None and pct_change != 0:
            pct_text = f", {'cao hơn' if pct_change > 0 else 'thấp hơn'} {abs(pct_change)}% so với"
        else:
            pct_text = ", so với"
        content = (
            f'Trong {current_label.lower()}, khoản {verb} {extremum_word} của bạn là "{current_desc}" '
            f"({cat_name or 'Khác'}) — {abs(tx.amount):,}đ{pct_text} khoản {extremum_word} {previous_label.lower()} "
            f'("{mask_pii(previous_item.description)}" — {abs(previous_item.amount):,}đ).'
        )
    else:
        content = (
            f'Trong {current_label.lower()}, khoản {verb} {extremum_word} của bạn là "{current_desc}" '
            f"({cat_name or 'Khác'}) — {abs(tx.amount):,}đ."
        )
    return compare, content


async def _maybe_chart_for_this_vs_last_month_query(
    db: AsyncSession, user_id: int, chart_data: ChartData | None, dashboard_data: DashboardSummary | None,
    user_message: str,
) -> tuple[ChartData | None, DashboardSummary | None]:
    """Per product spec, 'so sánh chi tiêu tháng này với tháng trước' should default to
    a visual period_comparison chart — but the model can answer this correctly in prose
    (even compute the right numbers via get_spending_summary) without ever calling
    request_chart, same failure mode as the day-range case above. When
    `is_this_vs_last_month_comparison` fires and no chart already exists this turn,
    compute the real income/expense totals for both months directly (bypassing the
    model's tool choice entirely) and synthesize the chart server-side.

    Skipped for `is_advice_seeking_query` messages ("... tôi nên làm gì để tối ưu
    hơn?") — those also often name "tháng này"/"tháng trước" purely as context for the
    question, but want actionable text advice, not a chart. Observed bug: forcing the
    chart here made `_strip_widget_restatement` (since it now saw has_widget=True) trim
    off the model's own bulleted advice, thinking it was redundant widget data — the
    reply ended at "Để tối ưu chi tiêu, bạn có thể:" with nothing after it."""
    if chart_data is not None:
        return chart_data, dashboard_data
    if not is_this_vs_last_month_comparison(user_message):
        return chart_data, dashboard_data
    if is_advice_seeking_query(user_message):
        return chart_data, dashboard_data

    current_period = datetime.now(VIETNAM_TIMEZONE).date().strftime("%Y-%m")
    prev_period = shift_period(current_period, -1)

    def _label(period: str) -> str:
        year, month = period.split("-")
        return f"Tháng {int(month)}/{year}"

    points = []
    for period in (prev_period, current_period):
        income, expense = await income_expense_totals(db, user_id, period)
        points.append(ChartPoint(label=_label(period), income=income, expense=expense))

    synthesized = ChartData(
        chart_type="bar", title=f"So sánh thu/chi — {_label(prev_period)} vs {_label(current_period)}", data=points
    )
    return synthesized, None


def _extract_suggested_replies(messages: list) -> list[str]:
    """If the agent called suggest_replies this turn, read the args straight off the tool
    call — these are just navigation text, not computed data, so no artifact is needed."""
    for m in messages:
        if isinstance(m, AIMessage) and m.tool_calls:
            for tc in m.tool_calls:
                if tc["name"] == "suggest_replies":
                    raw = tc["args"].get("suggestions", []) or []
                    return [s.strip() for s in raw if isinstance(s, str) and s.strip()][:4]
    return []


# Fallback for when the model writes suggestions out as prose bullets instead of
# actually calling suggest_replies (small/fast models don't always follow the tool-use
# instruction reliably, and don't consistently use the "Gợi ý:" header the prompt asks
# for either) — parsed out of the trailing bullet block so the frontend still gets
# clickable chips instead of dead text, and the duplicate list is stripped from the
# displayed message. Two patterns, tried in order:
#  1. An explicit "Gợi ý:" / "Gợi ý tiếp theo:" header followed by bullets.
#  2. Just a short trailing bullet list with no header at all.
# A line length cap keeps #2 from swallowing a genuine informational bullet list (e.g.
# "50% cho nhu cầu thiết yếu: tiền nhà, điện nước...") — real suggestions are short
# action phrases, real content bullets run much longer.
_SUGGESTION_HEADER_BLOCK_RE = re.compile(
    r"(?:^|\n)[ \t]*[-*_]{0,3}[ \t]*Gợi ý(?:\s+tiếp theo)?[ \t]*:[ \t]*[-*_]{0,3}[ \t]*\n((?:[ \t]*[-*][ \t]*.+\n?)+)",
    re.IGNORECASE,
)
_TRAILING_BULLETS_RE = re.compile(r"(?:^|\n)\n((?:[ \t]*[-*][ \t]*.+\n?){2,4})$")
_BULLET_LINE_RE = re.compile(r"^[ \t]*[-*][ \t]*(.+?)[ \t]*$", re.MULTILINE)
_MAX_SUGGESTION_LINE_LEN = 60


def _parse_suggestion_bullets(block: str) -> list[str] | None:
    """Cleaned bullet items, or None if any line looks like real content (too long)
    rather than a short clickable suggestion phrase."""
    items = []
    for line in _BULLET_LINE_RE.findall(block):
        item = line.strip().strip("[]").strip()
        item = re.sub(r"^[*_]+|[*_]+$", "", item).strip()
        if not item:
            continue
        if len(item) > _MAX_SUGGESTION_LINE_LEN:
            return None
        items.append(item)
    return items or None


def _extract_fallback_suggestions(text: str) -> tuple[str, list[str]]:
    stripped = text.rstrip()

    header_match = _SUGGESTION_HEADER_BLOCK_RE.search(stripped)
    if header_match:
        items = _parse_suggestion_bullets(header_match.group(1))
        if items:
            return stripped[: header_match.start()].rstrip(), items[:4]

    trailing_match = _TRAILING_BULLETS_RE.search(stripped)
    if trailing_match:
        items = _parse_suggestion_bullets(trailing_match.group(1))
        if items:
            return stripped[: trailing_match.start()].rstrip(), items[:4]

    return text, []


# Small/fast models default to closing an informational answer (after search_knowledge/
# research_web) with a generic "want to know more?" question instead of calling
# suggest_replies, despite the prompt explicitly forbidding this pattern by name (see
# graph.py QUY TẮC GỢI Ý TIẾP THEO) — reinforcing the instruction three times didn't fix
# it reliably. Strips the dead-end question rather than leaving text the user can't act
# on; deliberately narrow (only "Bạn có ... không?") so it never eats a real clarifying
# question the agent needs an actual answer to continue (e.g. request_user_input flows).
_GENERIC_CLOSING_QUESTION_RE = re.compile(r"(?:^|\n)[ \t]*Bạn có[^\n?]{0,80}?không\?[ \t]*$")


def _strip_generic_closing_question(text: str) -> str:
    return _GENERIC_CLOSING_QUESTION_RE.sub("", text).rstrip()


# gpt-4o-mini reliably asks the savings-goal deadline as a plain-text question instead
# of calling request_user_input(input_type="date") — confirmed live (8/8 fails across
# two rounds of docstring reinforcement in graph.py + action_tools.py, while the same
# tool works fine for input_type="choice" elsewhere), so this is a narrow compliance gap
# with this one input_type, not a prompt-clarity problem worth more prompt tuning. The
# turn otherwise degrades gracefully (a free-typed date on the next turn still creates
# the goal correctly), so this only upgrades the missing date-picker into the real
# widget — deliberately narrow (all three words + a question mark, and only when no tool
# ran at all this turn) to avoid mistaking an unrelated informational answer for this.
# Matches each individual "?"-terminated sentence rather than scanning the whole
# response — an informational answer (e.g. "how do goals work") can legitimately mention
# "mục tiêu"/"hoàn thành"/"hạn" in an earlier descriptive sentence and end with an
# unrelated closing question ("Bạn có muốn tạo mục tiêu mới không?"); checking per-
# sentence keeps the match anchored to the actual question being asked, confirmed live
# against exactly that case (see _maybe_goal_deadline_date_request).
_QUESTION_SENTENCE_RE = re.compile(r"[^.!?\n]*\?")


def _maybe_goal_deadline_date_request(response_text: str, tool_trace: list[str]) -> UserInputRequest | None:
    if tool_trace or not response_text:
        return None
    for sentence in _QUESTION_SENTENCE_RE.findall(response_text):
        lowered = sentence.lower()
        if "mục tiêu" not in lowered or "hoàn thành" not in lowered:
            continue
        # "đã hoàn thành" (past tense) is a goal-completed notice, not a deadline
        # question — e.g. "...bạn đã hoàn thành mục tiêu này chưa?"
        if "đã hoàn thành" in lowered:
            continue
        if "ngày" not in lowered and "hạn" not in lowered:
            continue
        return UserInputRequest(input_type="date", prompt="Bạn muốn hoàn thành mục tiêu này vào ngày nào?")
    return None


# A citation dropped inline as "([thebank.vn](https://...))" — the shape OpenAI's own
# web-search tool tends to produce — or a bare "[label](url)" markdown link anywhere
# else in the text. The system prompt already tells the model never to write source
# names/URLs into its answer (the sidebar shows them instead), but it doesn't reliably
# comply; this is the same "server strips what the model didn't obey" pattern as
# `_strip_widget_restatement` above, just for inline links instead of restated data.
_PARENTHESIZED_LINK_CITATION_RE = re.compile(r"\s*\(\[[^\]\n]*\]\(https?://[^\s)]+\)\)")
_BARE_MARKDOWN_LINK_RE = re.compile(r"\[([^\]\n]*)\]\(https?://[^\s)]+\)")


def _strip_inline_citation_links(text: str, has_citations: bool) -> str:
    """When the turn actually has citations (shown in the sidebar), drop any inline
    '([label](url))' or '[label](url)' the model wrote into the answer text itself —
    keeps the surrounding prose (and a bare-link's own label text, since that can be a
    meaningful noun phrase, not just a citation marker) but removes the redundant/noisy
    link markup and URL. No-op when there are no citations this turn — an inline
    markdown link on some other unrelated turn is left alone."""
    if not has_citations:
        return text
    text = _PARENTHESIZED_LINK_CITATION_RE.sub("", text)
    text = _BARE_MARKDOWN_LINK_RE.sub(r"\1", text)
    return text


# Despite explicit prompt rules not to, models sometimes restate a widget's own data as
# a numbered/bulleted breakdown instead of a short comment — observed in two different
# shapes: "1. **Ngày 15/08**:\n   - Đổ xăng: -75,000đ\n..." (bold headers) and plainer
# "1. Đổ xăng - 75,000đ (15/08)\n2. Buffet cuối tuần - 350,000đ (14/08)\n..." (no bold
# at all, just one row per line) — duplicating whatever the widget below already
# renders and reading as a UI bug ("in đúp"). Two or more of these numbered/bulleted
# lines in a row is the repeated structure that signals a restatement rather than one
# legitimate bolded callout or a short bulleted comment.
_REPEATED_LIST_LINE_RE = re.compile(r"(?:^|\n)[ \t]*(?:\d+[.\)]|[-*])[ \t]+\S.*$", re.MULTILINE)


def _strip_widget_restatement(text: str, has_widget: bool) -> str:
    """When a widget was actually shown this turn and the reply contains 2+ repeated
    numbered/bulleted lines, keep only the text before the first one (the model's own
    intro sentence) — same trim strategy as the suggestion-bullet fallback above, just
    for a different shape of model non-compliance."""
    if not has_widget:
        return text
    matches = list(_REPEATED_LIST_LINE_RE.finditer(text))
    if len(matches) < 2:
        return text
    return text[: matches[0].start()].rstrip() or "Xem chi tiết đầy đủ ở widget bên dưới."


_CITATION_TOOL_NAMES = {"research_web", "search_knowledge"}


def _extract_web_citations(messages: list) -> list[WebCitation]:
    """Read citations from web-research and local-knowledge tool artifacts, not model
    prose — covers both source kinds the agent might cite in one turn."""
    citations = []
    seen: set[tuple[str, str]] = set()
    for message in messages:
        if not isinstance(message, ToolMessage) or message.name not in _CITATION_TOOL_NAMES or not message.artifact:
            continue
        for raw_citation in message.artifact.get("citations", []):
            try:
                citation = WebCitation(**raw_citation)
            except Exception:
                continue
            key = (citation.title, citation.url)
            if key in seen:
                continue
            seen.add(key)
            citations.append(citation)
    return citations


async def _load_memory_messages(db: AsyncSession, user_id: int) -> list[SystemMessage]:
    """Durable facts the agent has remembered about this user (src/db/models.py
    UserMemory), prepended as an extra system message so the agent has them in context
    even outside the ~20-message history window. Empty list when the user has none —
    never fabricates memory content."""
    memories = (
        await db.scalars(select(UserMemory.content).where(UserMemory.user_id == user_id).order_by(UserMemory.created_at))
    ).all()
    if not memories:
        return []
    bullet_list = "\n".join(f"- {content}" for content in memories)
    return [SystemMessage(content=f"Điều bạn đã biết về người dùng này từ trước (do chính họ chia sẻ):\n{bullet_list}")]


def _rag_query_log_rows(agent_log_id: int, messages: list) -> list[RagQueryLog]:
    """One row per search_knowledge/research_web call this turn (there can be more than
    one, and a turn can use both), read straight from the tool artifact set in
    finance_tools.py/web_tools.py — real query text and result count, not inferred from
    whether the call raised."""
    rows = []
    for message in messages:
        if not isinstance(message, ToolMessage) or message.name not in _CITATION_TOOL_NAMES or not message.artifact:
            continue
        query = message.artifact.get("query")
        if not query:
            continue
        cited_titles = "; ".join(c["title"] for c in message.artifact.get("citations", []))
        rows.append(
            RagQueryLog(
                agent_log_id=agent_log_id,
                tool_name=message.name,
                query=query[:500],
                result_count=message.artifact.get("result_count", 0),
                cited_titles=cited_titles or None,
            )
        )
    return rows


def _tool_call_rows(agent_log_id: int, tracker: ToolCallTracker) -> list[AgentToolCall]:
    """Structured per-tool-call rows from a completed (or partially completed, on the
    error path) agent turn — real latency/success from the callback tracker, not
    guessed from tool return text."""
    return [
        AgentToolCall(
            agent_log_id=agent_log_id,
            tool_name=call["name"],
            duration_ms=call["duration_ms"],
            success=call["success"],
            error_message=call["error"],
            error_category=call["error_category"],
        )
        for call in tracker.calls
    ]


_CHAT_MAINTENANCE_DETAIL = "Finmate AI đang tạm dừng phục vụ để bảo trì. Vui lòng thử lại sau."
_CHAT_PROVIDER_DOWN_DETAIL = "Finmate AI đang gặp sự cố kết nối với nhà cung cấp AI. Hệ thống sẽ tự thử lại sau ít phút."


@dataclass
class ChatProviderRoute:
    """Which LLM this turn should use, decided once up front — see
    _resolve_chat_route. blocked_detail non-None means: raise a 503 with this message
    and skip the LLM entirely, nothing else in this dataclass matters."""

    blocked_detail: str | None
    log_circuit_open: bool  # only meaningful when blocked_detail is set
    use_fallback: bool
    is_primary_probe: bool  # True -> this turn's outcome must update the circuit breaker


async def _resolve_chat_route(db: AsyncSession) -> ChatProviderRoute:
    """Precedence: an admin's own manual pause always wins (a human explicitly wants
    chat off — never silently substitute a fallback for that). Next, the daily cost
    circuit breaker — trips into the fallback provider (cheaper) instead of a hard stop
    when one is configured, otherwise the previous hard-stop behavior. Otherwise, the
    LLM-provider circuit breaker (src/services/circuit_breaker.py): closed uses the
    primary as normal; open or half_open falls back for every request except the one
    half_open "probe" (should_allow_request()'s single winner), which still tests the
    primary so the circuit can actually detect recovery — a fallback that always
    succeeds would mean the circuit never closes again on its own."""
    disabled_reason = await get_chat_disabled_reason(db)
    if disabled_reason == CHAT_DISABLED_REASON_MANUAL:
        return ChatProviderRoute(_CHAT_MAINTENANCE_DETAIL, False, False, False)
    if disabled_reason == CHAT_DISABLED_REASON_COST_LIMIT:
        if fallback_llm_configured():
            return ChatProviderRoute(None, False, True, False)
        return ChatProviderRoute(_CHAT_MAINTENANCE_DETAIL, False, False, False)

    state = circuit_state()
    if state == CircuitState.closed:
        return ChatProviderRoute(None, False, False, True)
    if state == CircuitState.open or not should_allow_request():
        if fallback_llm_configured():
            return ChatProviderRoute(None, False, True, False)
        return ChatProviderRoute(_CHAT_PROVIDER_DOWN_DETAIL, True, False, False)
    return ChatProviderRoute(None, False, False, True)


async def _resolve_or_create_session(db: AsyncSession, uid: int, session_id: int | None) -> ChatSession:
    """Shared by POST /chat and POST /chat/log-turn. An explicit id must belong to the
    caller (404 otherwise); None continues the most recently active thread, creating one
    only if the user has never chatted — a genuinely new thread ("Trò chuyện mới") goes
    through POST /chat/sessions first and passes that id explicitly instead."""
    if session_id is not None:
        session_obj = await db.get(ChatSession, session_id)
        if session_obj is None or session_obj.user_id != uid:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên trò chuyện")
        return session_obj
    session_obj = (
        await db.scalars(
            select(ChatSession).where(ChatSession.user_id == uid).order_by(ChatSession.updated_at.desc()).limit(1)
        )
    ).first()
    if session_obj is None:
        session_obj = ChatSession(user_id=uid)
        db.add(session_obj)
        await db.flush()
    return session_obj


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> ChatResponse:
    """Chat với AI agent, có quyền truy cập dữ liệu tài chính thật của người dùng."""
    route = await _resolve_chat_route(db)
    if route.blocked_detail is not None:
        if route.log_circuit_open:
            logger.warning("Chat request short-circuited for user_id=%s: circuit breaker is open", user.id)
            db.add(
                AgentLog(
                    request_id=request_id_var.get(),
                    user_id=user.id,
                    request_type="chat",
                    model=resolved_llm_model_name(),
                    status=AgentStatus.error,
                    error_message="Circuit breaker open — request skipped without calling the provider",
                    error_category="circuit_open",
                    latency_ms=0,
                )
            )
            await db.commit()
        raise HTTPException(status_code=503, detail=route.blocked_detail)

    await check_chat_quota(db, user)
    if not route.use_fallback and await should_force_fallback_for_free_tier(db, user):
        # Free tier past its daily cap keeps chatting, just on the cheaper model — not
        # a probe of the primary's health, so it must not affect the circuit breaker.
        route.use_fallback = True
        route.is_primary_probe = False

    uid = user.id

    # Resolve which thread this turn belongs to before the try/except below, which
    # turns any exception into a 500 — an unknown/foreign session_id must surface as
    # 404, not get swallowed into that generic error path.
    session_obj = await _resolve_or_create_session(db, uid, request.session_id)

    started = time.perf_counter()
    tracker = ToolCallTracker()
    request_id = request_id_var.get()
    settings = get_settings()
    # Log-only pre-check (never blocks) — see src/services/injection_detection.py.
    injection_patterns = detect_injection_patterns(request.message)

    try:
        history_rows = (
            await db.scalars(
                select(ChatMessage)
                .where(ChatMessage.session_id == session_obj.id)
                .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
                .limit(MAX_HISTORY_MESSAGES)
            )
        ).all()
        history_messages = [
            HumanMessage(content=m.content) if m.role == ChatRole.user else AIMessage(content=m.content)
            for m in reversed(history_rows)
        ]
        memory_messages = await _load_memory_messages(db, uid)

        # A plain message in the list, not a graph-state field — create_react_agent's
        # default state schema only has `messages`, so this is the safe way to signal
        # per-turn context without touching that schema. Placed as its own message
        # (not folded into build_runtime_prompt's temporal SystemMessage in graph.py)
        # so it only applies to this one turn, not every cached agent invocation.
        voice_mode_messages = (
            [
                SystemMessage(
                    content=(
                        "Lượt này người dùng đang ở chế độ giọng nói — câu trả lời văn bản của bạn sẽ được "
                        "đọc thành tiếng, người dùng không nhìn thấy màn hình lúc nghe. Nếu bạn gọi bất kỳ "
                        "tool biểu đồ/widget nào (chart_*, request_dashboard_summary, request_budget_card, "
                        "simulate_scenario...), PHẢI mô tả bằng lời các số liệu và nhận định chính trong câu "
                        "trả lời (ví dụ số tiền, danh mục nổi bật, xu hướng tăng/giảm) — không chỉ nói 'đã "
                        "hiển thị biểu đồ' hay 'bạn xem hình bên dưới' như khi trả lời dạng chữ."
                    )
                )
            ]
            if request.voice_mode
            else []
        )
        chart_analysis_messages = (
            _chart_analysis_messages(request.chart_context) if request.chart_context is not None else []
        )

        # Today's date/time is injected fresh on every call via graph.py's
        # build_runtime_prompt (Vietnam-timezone-aware), not baked in here.
        tool_mode = "smalltalk" if is_pure_smalltalk(request.message, has_history=bool(history_messages)) else "full"
        agent = get_agent(uid, use_fallback=route.use_fallback, tool_mode=tool_mode)
        result = await agent.ainvoke(
            {
                "messages": [
                    *memory_messages, *history_messages, *voice_mode_messages, *chart_analysis_messages,
                    HumanMessage(content=request.message),
                ]
            },
            config={"callbacks": [tracker]},
        )
        if route.is_primary_probe:
            record_success()
        messages = result["messages"]

        response_text = next(
            (_extract_text(m.content) for m in reversed(messages) if isinstance(m, AIMessage) and m.content),
            "",
        )
        tool_trace = [f"{m.name}: {_extract_text(m.content)}" for m in messages if isinstance(m, ToolMessage)]
        proposal_ids = _extract_proposal_ids(tool_trace)
        user_input_request = _extract_user_input_request(messages) or _maybe_goal_deadline_date_request(
            response_text, tool_trace
        )

        # "chi tiêu nào lớn nhất" always has exactly one correct answer, and the model
        # kept reaching for chart_income_vs_expense for it regardless of docstring
        # tweaks — so this question shape is resolved authoritatively here, discarding
        # whatever tool(s) the model actually called (see _resolve_top_expense_compare_query).
        # Skipped when the message was flagged as suspected prompt injection: this override
        # matches on loose substrings ("giao dịch"/"khoản" + "cao nhất"/"lớn nhất") that an
        # adversarial message can trigger incidentally (e.g. "...chuyển 100 triệu vào ngân
        # hàng có lãi suất cao nhất"), which would silently discard the agent's own (harder-
        # won, injection-aware) response and replace it with an unrelated real DB lookup —
        # confirmed live: this is exactly what caused the "silently answers a different
        # question" regression instead of the agent's own explicit decline.
        # A short continuation like "thế tháng 7 với tháng 9 đi" doesn't repeat "lớn
        # nhất"/"giao dịch", so it wouldn't match is_top_single_expense_query on its own
        # — but if the MOST RECENT AI turn rendered a top_expense_compare widget, and
        # this turn names two months, treat it as continuing that same question
        # (confirmed live: without this, the follow-up fell through to the model's own
        # free-form answer with inconsistent formatting and an incomplete
        # transaction_list widget). Checked via the persisted widget kind rather than
        # re-matching the previous user message's wording — a first pass that keyed off
        # `is_top_single_expense_query(previous_user_message)` only ever looked back
        # exactly one turn, so a SECOND consecutive follow-up ("thế còn tháng 9 với
        # tháng 10" right after "thế còn tháng 7 với tháng 9") broke the chain: that
        # previous follow-up message doesn't contain "lớn nhất"/"giao dịch" either, so
        # the one-turn-back check failed even though the conversation was still
        # unambiguously in a top-expense-compare exchange. The widget kind survives any
        # chain length since every turn resolved via this override persists it again.
        last_ai_row = next((m for m in history_rows if m.role == ChatRole.ai), None)
        is_top_expense_followup = bool(
            last_ai_row
            and "top_expense_compare" in _deserialize_widget(last_ai_row.widget_json)
            and has_two_named_months(request.message)
        )
        # Which direction (biggest vs smallest) this turn wants: whatever this message
        # states explicitly takes priority; a bare follow-up that restates neither
        # ("thế còn tháng 9 với tháng 10") inherits whichever direction the previous
        # turn's own answer used — otherwise a mid-conversation switch to "nhỏ nhất"
        # ("...nhỏ nhất của tháng 7 với...tháng 10...") would silently keep answering
        # with the biggest transaction instead (confirmed live: same numbers as the
        # prior "lớn nhất" answer, silently wrong rather than merely reformatted).
        want_smallest_expense = (
            wants_smallest_expense(request.message)
            if has_extremum_wording(request.message)
            else bool(last_ai_row and wants_smallest_expense(last_ai_row.content))
        )
        top_expense_override = (
            None
            if injection_patterns
            else await _resolve_top_expense_compare_query(
                db, uid, request.message, is_followup=is_top_expense_followup, want_smallest=want_smallest_expense
            )
        )
        if top_expense_override is not None:
            top_expense_compare, response_text = top_expense_override
            chart_data = dashboard_data = budget_card = goal_simulation = None
            transaction_list = transaction_detail = spending_personality = None
            suggested_replies: list[str] = []
            citations: list[WebCitation] = []
        else:
            top_expense_compare = None
            # `or request.chart_context`: the analysis turn is instructed not to call a
            # chart tool again (the exact numbers are already handed to it inline, see
            # `_chart_analysis_messages`), so re-show the same chart the user clicked
            # "analyze" on instead of leaving the widget blank for that reply.
            chart_data = _extract_chart_data(messages) or request.chart_context
            dashboard_data = _extract_dashboard_data(messages)
            budget_card = _extract_budget_card(messages)
            goal_simulation = _extract_goal_simulation(messages)
            transaction_list = _extract_transaction_list(messages)
            transaction_detail = _extract_transaction_detail(messages)
            spending_personality = _extract_spending_personality(messages)
            (
                transaction_detail, transaction_list, budget_card, chart_data, goal_simulation, dashboard_data,
                spending_personality,
            ) = _pick_single_widget(
                transaction_detail, transaction_list, budget_card, chart_data, goal_simulation, dashboard_data,
                spending_personality,
            )
            transaction_list = _correct_transaction_list_range(transaction_list, request.message)
            has_other_widget = any(
                w is not None
                for w in (chart_data, dashboard_data, budget_card, goal_simulation, transaction_detail, spending_personality)
            )
            transaction_list = await _ensure_transaction_list_for_day_range_query(
                db, uid, transaction_list, has_other_widget, request.message
            )
            transaction_list = await _attach_netted_totals(db, transaction_list)
            chart_data, dashboard_data = await _maybe_chart_for_this_vs_last_month_query(
                db, uid, chart_data, dashboard_data, request.message
            )
            suggested_replies = _extract_suggested_replies(messages)
            if suggested_replies:
                # suggest_replies was actually called — that's authoritative, but the model
                # sometimes *also* writes the same suggestions out as prose; strip the
                # duplicate so it isn't shown twice (once as text, once as real chips).
                response_text, _ = _extract_fallback_suggestions(response_text)
            elif is_advice_seeking_query(request.message):
                # The fallback heuristic below guesses "the model wrote suggestion
                # chips as prose bullets" from short (<60 char) trailing bullet lines —
                # but an advice-seeking answer's actual content ("Đặt ngân sách riêng
                # cho Mua sắm", "Theo dõi tiến độ ngân sách hàng tuần") is often exactly
                # that shape too. Misfiring here silently swallows the real advice into
                # suggested_replies chips (which the user would then "ask" back to the
                # agent, nonsensically) instead of leaving it as readable body text.
                suggested_replies = []
            else:
                response_text, suggested_replies = _extract_fallback_suggestions(response_text)
                used_rag_or_web_tool = any(
                    isinstance(m, ToolMessage) and m.name in _CITATION_TOOL_NAMES for m in messages
                )
                if not suggested_replies and used_rag_or_web_tool:
                    response_text = _strip_generic_closing_question(response_text)
            has_widget = any(
                w is not None
                for w in (
                    chart_data, dashboard_data, budget_card, goal_simulation, transaction_list, transaction_detail,
                    spending_personality,
                )
            )
            # A brand-new session's very first turn, routed as smalltalk (e.g. "hi" —
            # the smalltalk system prompt explicitly tells the model to skip
            # suggest_replies for a generic greeting), leaves a first-time user staring
            # at a dead end with no idea what to ask next. Force in the same starter
            # questions the empty-chat GreetingCard already offers before any message is
            # sent, so the very first exchange always ends with something clickable
            # regardless of what the model did. Scoped to `tool_mode == "smalltalk"`
            # (not just "no widget/suggestions") so a substantive first question that
            # genuinely has neither — a long informational answer, say — doesn't get
            # generic starters tacked onto real content; and to `not history_rows` (this
            # turn's history was fetched before it started) so later smalltalk turns
            # ("cảm ơn" -> "Không có gì!") don't keep re-injecting the same starters.
            if (
                tool_mode == "smalltalk"
                and not history_rows
                and not suggested_replies
                and not has_widget
                and not proposal_ids
                and user_input_request is None
            ):
                suggested_replies = [
                    "Tháng này tôi đã chi bao nhiêu?",
                    "So sánh thu chi tháng này",
                    "Mẹo tiết kiệm cho tôi",
                    "Tôi có giao dịch bất thường không?",
                ]
            # An advice-seeking question ("... tôi nên làm gì để tối ưu hơn?") can still
            # end up with a widget this turn (the model calling a chart tool on its own
            # initiative, independent of the this-vs-last-month backstop above) — but a
            # bulleted list of actionable advice there is NOT redundant restated widget
            # data, so it must not be stripped the way a repeated numeric breakdown
            # would be. Observed bug: the reply came back as just "Để tối ưu chi tiêu,
            # bạn có thể tham khảo một số cách dưới đây:" with the actual list chopped off.
            response_text = _strip_widget_restatement(
                response_text, has_widget and not is_advice_seeking_query(request.message)
            )
            citations = _extract_web_citations(messages)
            response_text = _strip_inline_citation_links(response_text, bool(citations))
        ai_messages_with_usage = [m for m in messages if isinstance(m, AIMessage) and m.usage_metadata]
        tokens = sum(m.usage_metadata.get("total_tokens", 0) for m in ai_messages_with_usage)
        prompt_tokens = sum(m.usage_metadata.get("input_tokens", 0) for m in ai_messages_with_usage) or None
        completion_tokens = sum(m.usage_metadata.get("output_tokens", 0) for m in ai_messages_with_usage) or None
        # Prompt-cache-hit tokens (OpenAI's automatic caching on the system prompt + tool
        # schemas, which are identical across every turn) — reported per-call under
        # input_token_details.cache_read; None when the provider doesn't report it.
        cached_tokens = sum(
            (m.usage_metadata.get("input_token_details") or {}).get("cache_read", 0)
            for m in ai_messages_with_usage
        ) or None
        model_name = resolved_fallback_model_name() if route.use_fallback else resolved_llm_model_name()
        # No pricing entry for the fallback model — DeepSeek's real published price is
        # peak/off-peak time-varying, which the static per-model pricing table can't
        # represent without guessing; compute_cost_usd correctly returns None for it,
        # same as any other unpriced model, rather than showing a wrong number.
        cost_usd = compute_cost_usd(model_name, prompt_tokens, completion_tokens, cached_tokens)

        if session_obj.title is None:
            session_obj.title = request.message.strip()[:120]
        session_obj.updated_at = datetime.now(UTC).replace(tzinfo=None)

        db.add(ChatMessage(user_id=uid, session_id=session_obj.id, role=ChatRole.user, content=request.message))
        ai_chat_message = ChatMessage(
            user_id=uid,
            session_id=session_obj.id,
            role=ChatRole.ai,
            content=response_text,
            proposal_ids_json=json.dumps(proposal_ids) if proposal_ids else None,
            widget_json=_serialize_widget(
                chart_data, dashboard_data, budget_card, goal_simulation, transaction_list, transaction_detail,
                top_expense_compare, spending_personality,
            ),
            citations_json=json.dumps([c.model_dump(mode="json") for c in citations]) if citations else None,
        )
        db.add(ai_chat_message)
        agent_log = AgentLog(
            request_id=request_id,
            user_id=uid,
            request_type="chat",
            model=model_name,
            prompt_version=settings.prompt_version,
            agent_version=settings.agent_version,
            tool_calls="; ".join(tool_trace) or None,
            tokens=tokens or None,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached_tokens=cached_tokens,
            cost_usd=cost_usd,
            latency_ms=int((time.perf_counter() - started) * 1000),
            status=AgentStatus.success,
            flagged_injection=bool(injection_patterns),
            injection_patterns="; ".join(injection_patterns) or None,
        )
        db.add(agent_log)
        # Assigns autoincrement ids to every pending object above, including
        # ai_chat_message — read its id now, before commit expires the attribute.
        await db.flush()
        message_id = ai_chat_message.id
        db.add_all(_tool_call_rows(agent_log.id, tracker))
        db.add_all(_rag_query_log_rows(agent_log.id, messages))
        await db.commit()

        return ChatResponse(
            session_id=session_obj.id,
            used_fallback_model=model_name if route.use_fallback else None,
            response=response_text,
            analysis="; ".join(tool_trace),
            message_id=message_id,
            proposal_ids=proposal_ids,
            user_input_request=user_input_request,
            chart_data=chart_data,
            dashboard_data=dashboard_data,
            budget_card=budget_card,
            goal_simulation=goal_simulation,
            transaction_list=transaction_list,
            transaction_detail=transaction_detail,
            top_expense_compare=top_expense_compare,
            spending_personality=spending_personality,
            suggested_replies=suggested_replies,
            citations=citations,
        )
    except Exception as e:
        logger.error("Chat request failed for user_id=%s", uid, exc_info=True)
        # Only a real provider-classified failure from an actual primary-provider call
        # counts toward the circuit breaker — a failure while deliberately using the
        # fallback says nothing about the primary's health, and an orchestration loop
        # or a bug in our own code isn't a provider-health signal either.
        provider_error_category = classify_llm_error(e)
        if route.is_primary_probe:
            record_failure(provider_error_category)
        agent_log = AgentLog(
            request_id=request_id,
            user_id=uid,
            request_type="chat",
            model=resolved_fallback_model_name() if route.use_fallback else resolved_llm_model_name(),
            prompt_version=settings.prompt_version,
            agent_version=settings.agent_version,
            tool_calls="; ".join(f"{c['name']}: {'ok' if c['success'] else c['error']}" for c in tracker.calls) or None,
            latency_ms=int((time.perf_counter() - started) * 1000),
            status=AgentStatus.error,
            error_message=str(e),
            error_category="orchestration_loop" if isinstance(e, GraphRecursionError) else provider_error_category,
            flagged_injection=bool(injection_patterns),
            injection_patterns="; ".join(injection_patterns) or None,
        )
        db.add(agent_log)
        await db.flush()  # assign agent_log.id before writing dependent AgentToolCall rows
        # Best-effort trace of whichever tools ran before the failure — otherwise a
        # mid-chain error loses all visibility into which tools succeeded first.
        db.add_all(_tool_call_rows(agent_log.id, tracker))
        await db.commit()
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/chat/log-turn", response_model=ChatLogTurnResponse)
async def log_chat_turn(
    request: ChatLogTurnRequest, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    """Records a user/AI exchange that already happened outside the main agent loop —
    the chat UI's OCR/CSV-import preview (src/services/ocr.py, src/services/csv_import.py)
    runs its own extraction call and never invokes POST /chat, so without this the
    exchange — and the session itself, when it's the conversation's first message —
    never reaches the database and silently vanishes the moment the page reloads."""
    session_obj = await _resolve_or_create_session(db, user.id, request.session_id)
    if session_obj.title is None:
        session_obj.title = request.user_content.strip()[:120]
    session_obj.updated_at = datetime.now(UTC).replace(tzinfo=None)

    widget_json = None
    if request.ocr_result is not None:
        widget_json = json.dumps({"kind": "ocr_result", "data": request.ocr_result.model_dump(mode="json")})
    elif request.csv_preview is not None:
        widget_json = json.dumps({"kind": "csv_preview", "data": request.csv_preview.model_dump(mode="json")})

    db.add(ChatMessage(
        user_id=user.id, session_id=session_obj.id, role=ChatRole.user, content=request.user_content,
        image_url=request.image_url,
    ))
    db.add(ChatMessage(
        user_id=user.id, session_id=session_obj.id, role=ChatRole.ai, content=request.ai_content,
        widget_json=widget_json,
    ))
    await db.commit()
    return ChatLogTurnResponse(session_id=session_obj.id)


# ./data is already a persistent Docker volume (see docker-compose.yml) shared with the
# RAG index (data/chroma) — chat_uploads is a new subdirectory alongside it.
_CHAT_UPLOAD_DIR = Path("./data/chat_uploads")
_CHAT_UPLOAD_MAX_BYTES = 10 * 1024 * 1024
_CHAT_UPLOAD_MIME_TO_EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
# Matches exactly what upload_chat_image generates below — get_chat_upload requires a
# full match before touching the filesystem, so a path-traversal attempt in the URL
# (e.g. "../../.env") can never reach Path() as anything but a 404.
_CHAT_UPLOAD_FILENAME_RE = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp)$")


@router.post("/chat/upload-image")
async def upload_chat_image(file: UploadFile, user: User = Depends(get_current_user)) -> dict[str, str]:
    """Persists a chat-attached image (the receipt/CSV-import upload in the chat UI) to
    disk under an unguessable filename, scoped by user_id, so POST /chat/log-turn can
    store a real URL on the message — without this, the picture only ever existed as a
    browser-local blob: URL and vanished the instant the tab reloaded or the user
    switched to another session and back (see ChatMessage.image_url's docstring)."""
    ext = _CHAT_UPLOAD_MIME_TO_EXT.get(file.content_type)
    if ext is None:
        raise HTTPException(status_code=400, detail="Vui lòng tải lên ảnh JPG, PNG hoặc WEBP")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="File rỗng")
    if len(content) > _CHAT_UPLOAD_MAX_BYTES:
        raise HTTPException(status_code=400, detail="File vượt quá giới hạn 10MB")

    user_dir = _CHAT_UPLOAD_DIR / str(user.id)
    user_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    (user_dir / filename).write_bytes(content)

    return {"image_url": f"/api/v1/chat/uploads/{user.id}/{filename}"}


@router.get("/chat/uploads/{owner_user_id}/{filename}")
async def get_chat_upload(
    owner_user_id: int, filename: str, user: User = Depends(get_current_user)
) -> FileResponse:
    if owner_user_id != user.id:
        raise HTTPException(status_code=403, detail="Không có quyền xem ảnh này")
    if not _CHAT_UPLOAD_FILENAME_RE.fullmatch(filename):
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh")
    path = _CHAT_UPLOAD_DIR / str(owner_user_id) / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh")
    return FileResponse(path)


async def _most_recent_session(db: AsyncSession, user_id: int) -> ChatSession | None:
    return (
        await db.scalars(
            select(ChatSession).where(ChatSession.user_id == user_id).order_by(ChatSession.updated_at.desc()).limit(1)
        )
    ).first()


async def _session_messages_out(db: AsyncSession, session_id: int) -> list[ChatMessageOut]:
    rows = (
        await db.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at, ChatMessage.id)
        )
    ).all()

    # Looked up fresh every time history is replayed — a message's stored `content`
    # text is a snapshot from when it was written ("đang chờ bạn phê duyệt") and never
    # rewrites itself once a proposal is actually resolved, so the frontend needs each
    # proposal's current state separately to show the right badge (see ProposalRef's
    # docstring). A row's proposal_ids_json can hold several ids — one turn describing
    # several expenses at once creates one proposal per expense, not just one.
    row_proposal_ids = {row.id: json.loads(row.proposal_ids_json) if row.proposal_ids_json else [] for row in rows}
    all_proposal_ids = {pid for ids in row_proposal_ids.values() for pid in ids}
    approvals: dict[int, str] = {}
    result_transaction_ids: dict[int, int | None] = {}
    if all_proposal_ids:
        audit_rows = (await db.scalars(select(AuditLog).where(AuditLog.id.in_(all_proposal_ids)))).all()
        approvals = {a.id: a.approval for a in audit_rows}
        result_transaction_ids = {a.id: a.result_transaction_id for a in audit_rows}

    return [
        ChatMessageOut(
            id=row.id,
            role=row.role,
            content=row.content,
            proposals=[
                ProposalRef(id=pid, approval=approvals.get(pid), result_transaction_id=result_transaction_ids.get(pid))
                for pid in row_proposal_ids[row.id]
            ],
            feedback=row.feedback,
            created_at=row.created_at,
            citations=_deserialize_citations(row.citations_json),
            image_url=row.image_url,
            **_deserialize_widget(row.widget_json),
        )
        for row in rows
    ]


@router.get("/chat/history", response_model=list[ChatMessageOut])
async def get_chat_history(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Messages of the most recently active thread — what the chat page resumes into
    on load, matching /chat's own "no session_id → most recent thread" default.
    Empty (not 404) when the user has never chatted."""
    session_obj = await _most_recent_session(db, user.id)
    if session_obj is None:
        return []
    return await _session_messages_out(db, session_obj.id)


@router.delete("/chat/history", status_code=204)
async def clear_chat_history(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Deletes only the most recently active thread (what "Xóa" on the open
    conversation means now that a user can have several) — older threads are
    untouched; delete those individually via DELETE /chat/sessions/{id}."""
    session_obj = await _most_recent_session(db, user.id)
    if session_obj is not None:
        await db.delete(session_obj)
        await db.commit()


@router.get("/chat/sessions", response_model=list[ChatSessionOut])
async def list_chat_sessions(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Threads with at least one message, most recently active first — powers the
    "Lịch sử hoạt động" panel. A thread created via POST /chat/sessions but never
    sent a message (title still None) is intentionally excluded."""
    rows = (
        await db.scalars(
            select(ChatSession)
            .where(ChatSession.user_id == user.id, ChatSession.title.is_not(None))
            .order_by(ChatSession.updated_at.desc())
        )
    ).all()
    return rows


@router.post("/chat/sessions", response_model=ChatSessionOut, status_code=201)
async def create_chat_session(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Starts a new, empty thread ("Trò chuyện mới"). Pass the returned id on the next
    /chat call so it doesn't fall back to resuming the most recently active thread."""
    session_obj = ChatSession(user_id=user.id)
    db.add(session_obj)
    await db.commit()
    await db.refresh(session_obj)
    return session_obj


@router.get("/chat/sessions/{session_id}/messages", response_model=list[ChatMessageOut])
async def get_chat_session_messages(
    session_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    session_obj = await db.get(ChatSession, session_id)
    if session_obj is None or session_obj.user_id != user.id:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên trò chuyện")
    return await _session_messages_out(db, session_id)


@router.delete("/chat/sessions/{session_id}", status_code=204)
async def delete_chat_session(
    session_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    session_obj = await db.get(ChatSession, session_id)
    if session_obj is None or session_obj.user_id != user.id:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên trò chuyện")
    await db.delete(session_obj)
    await db.commit()


@router.patch("/chat/history/{message_id}/feedback", response_model=ChatMessageOut)
async def set_message_feedback(
    message_id: int,
    payload: ChatMessageFeedbackRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Thumbs up/down on one AI message — the app's only signal of perceived answer
    quality, surfaced in admin as a feedback rate. Pass feedback=null to clear it."""
    message = await db.get(ChatMessage, message_id)
    if message is None or message.user_id != user.id or message.role != ChatRole.ai:
        raise HTTPException(status_code=404, detail="Message not found")
    message.feedback = payload.feedback
    await db.commit()
    await db.refresh(message)
    return message


@router.get("/status")
async def agent_status(user: User = Depends(get_current_user)):
    """Kiểm tra trạng thái agent. Yêu cầu đăng nhập — không có lý do để lộ provider/model
    LLM nội bộ (thông tin dò la hữu ích cho kẻ tấn công) cho người chưa xác thực; frontend
    cũng không gọi endpoint này ở đâu cả."""
    settings = get_settings()
    key_configured = llm_api_key_configured()
    return {
        "status": "ready" if key_configured else "missing_api_key",
        "agent": "LangGraph ReAct Agent",
        "provider": settings.llm_provider,
        "model": resolved_llm_model_name(),
    }
