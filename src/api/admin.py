import calendar
import hashlib
import json
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Integer, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from src.config import get_settings
from src.db.base import get_db
from src.db.models import (
    ActionSource,
    AdminRole,
    AgentLog,
    AgentStatus,
    AgentToolCall,
    AlertHistory,
    ApprovalStatus,
    AuditLog,
    Category,
    ChatMessage,
    ChatRole,
    ClassificationStatus,
    RagQueryLog,
    Role,
    Subscription,
    SubscriptionTier,
    SubscriptionUpgradeRequest,
    SystemSetting,
    Transaction,
    User,
)
from src.models.schemas import (
    AdminAuditLogOut,
    AdminStatsOut,
    AdminSubscriptionUpdate,
    AdminUserAccessUpdate,
    AdminUserOut,
    AdminUserStatusUpdate,
    AgentCallsByDay,
    AgentLogDetailOut,
    AgentLogOut,
    AgentToolCallOut,
    AiOversightOut,
    AlertHistoryOut,
    ChatEnabledOut,
    ChatEnabledUpdate,
    CostCircuitBreakerOut,
    CostCircuitBreakerUpdate,
    DemoDataResult,
    DemoDataStatus,
    FeatureUsageOut,
    FeedbackTrendDay,
    OpsAlertOut,
    OpsStatusOut,
    ProposalTypeCount,
    RagToolBreakdown,
    RagZeroResultQuery,
    RevenueMockOut,
    ReviewCategoryOut,
    ReviewDecisionRequest,
    ReviewQueueItemOut,
    ReviewQueueOut,
    SubscriptionOut,
    ToolFailureSample,
    ToolHealthTrendDay,
    ToolStatOut,
    UserMetricsOut,
)
from src.services.alerts import evaluate_ops_alerts
from src.services.auth import effective_admin_role, require_admin, require_admin_roles
from src.services.circuit_breaker import circuit_state
from src.services.demo_data import demo_data_status, reset_demo_data, seed_demo_data
from src.services.health import check_database, check_llm_status, latency_percentile, recent_agent_latencies_ms
from src.services.llm import resolved_llm_model_name
from src.services.monitoring import get_feature_usage, get_mock_revenue, get_user_metrics
from src.services.system_settings import (
    CHAT_DISABLED_REASON_KEY,
    CHAT_DISABLED_REASON_MANUAL,
    CHAT_ENABLED_KEY,
    DAILY_COST_CIRCUIT_BREAKER_KEY,
    get_daily_cost_circuit_breaker,
    get_setting,
    set_setting,
)

MAX_ERROR_MESSAGE_LEN = 300  # tool error_message is an internal exception string, but truncated as a safety net anyway

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])

PII_EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
PII_LONG_NUMBER_RE = re.compile(r"(?<!\d)\d{6,}(?!\d)")


def _user_ref(user_id: int | None) -> str | None:
    if user_id is None:
        return None
    digest = hashlib.sha256(f"{get_settings().secret_key}:{user_id}".encode()).hexdigest()[:10]
    return f"usr_{digest}"


def _mask_sensitive_text(value: str | None, limit: int = 300) -> str:
    if not value:
        return ""
    masked = PII_EMAIL_RE.sub("[email]", value)
    masked = PII_LONG_NUMBER_RE.sub("[number]", masked)
    return masked[:limit]


def _mask_email(value: str | None) -> str | None:
    if not value or "@" not in value:
        return None
    local, domain = value.split("@", 1)
    return f"{local[:2]}***@{domain}"


# ---- Users ----


@router.get("/users", response_model=list[AdminUserOut])
async def list_users(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin_roles(AdminRole.super_admin)),
):
    users = (await db.scalars(select(User).order_by(User.created_at))).all()
    # Two lookup dicts instead of a join -- keeps this a plain list[User] fetch (no
    # ORM row-tuple juggling) and both tables are small (one row per user at most).
    tiers = dict((await db.execute(select(Subscription.user_id, Subscription.tier))).all())
    pending = dict(
        (
            await db.execute(
                select(SubscriptionUpgradeRequest.user_id, SubscriptionUpgradeRequest.requested_tier).where(
                    SubscriptionUpgradeRequest.status == ApprovalStatus.pending
                )
            )
        ).all()
    )
    return [
        AdminUserOut(
            id=u.id, full_name=u.full_name, email=u.email, role=u.role, admin_role=u.admin_role,
            status=u.status, created_at=u.created_at,
            tier=tiers.get(u.id, SubscriptionTier.free), pending_upgrade_request_tier=pending.get(u.id),
        )
        for u in users
    ]


@router.patch("/users/{user_id}/status", response_model=AdminUserOut)
async def update_user_status(
    user_id: int,
    payload: AdminUserStatusUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin_roles(AdminRole.super_admin)),
):
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    old_status = user.status.value
    user.status = payload.status
    db.add(AuditLog(
        user_id=user.id,
        actor_user_id=admin.id,
        action="Cập nhật trạng thái tài khoản",
        old_value=old_status,
        new_value=payload.status.value,
        source=ActionSource.admin,
        approval=ApprovalStatus.approved,
        result="success",
    ))
    await db.commit()
    await db.refresh(user)
    return user


@router.patch("/users/{user_id}/access", response_model=AdminUserOut)
async def update_user_access(
    user_id: int,
    payload: AdminUserAccessUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin_roles(AdminRole.super_admin)),
):
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id and payload.role != Role.admin:
        raise HTTPException(status_code=400, detail="Bạn không thể tự hạ quyền tài khoản đang đăng nhập")
    if payload.role == Role.admin and payload.admin_role is None:
        raise HTTPException(status_code=422, detail="Tài khoản admin phải có admin_role")

    if user.role == Role.admin and effective_admin_role(user) == AdminRole.super_admin:
        removes_super_admin = payload.role != Role.admin or payload.admin_role != AdminRole.super_admin.value
        if removes_super_admin:
            super_admin_count = await db.scalar(
                select(func.count(User.id)).where(
                    User.role == Role.admin,
                    or_(User.admin_role == AdminRole.super_admin.value, User.admin_role.is_(None)),
                )
            ) or 0
            if super_admin_count <= 1:
                raise HTTPException(status_code=409, detail="Hệ thống phải còn ít nhất một super admin")

    old_value = json.dumps({"role": user.role.value, "admin_role": user.admin_role}, ensure_ascii=False)
    user.role = payload.role
    user.admin_role = payload.admin_role if payload.role == Role.admin else None
    new_value = json.dumps({"role": user.role.value, "admin_role": user.admin_role}, ensure_ascii=False)
    db.add(AuditLog(
        user_id=user.id,
        actor_user_id=admin.id,
        action="Cập nhật quyền quản trị",
        old_value=old_value,
        new_value=new_value,
        source=ActionSource.admin,
        approval=ApprovalStatus.approved,
        result="success",
    ))
    await db.commit()
    await db.refresh(user)
    return user


@router.put("/users/{user_id}/subscription", response_model=SubscriptionOut)
async def update_user_subscription(
    user_id: int,
    payload: AdminSubscriptionUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin_roles(AdminRole.super_admin)),
):
    """Grants/changes a user's plan tier by hand — there's no payment gateway yet, so
    this is currently the only way (besides demo seed data) a user ends up on Plus/Pro.
    Idempotent-safe to call repeatedly (upserts the one Subscription row per user)."""
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    subscription = await db.scalar(select(Subscription).where(Subscription.user_id == user_id))
    old_value = f"{subscription.tier.value}" if subscription is not None else "free"

    period_end = payload.current_period_end
    if payload.tier == SubscriptionTier.free:
        period_end = None
    elif period_end is None:
        period_end = date.today() + timedelta(days=3650)

    if subscription is None:
        subscription = Subscription(
            user_id=user_id, tier=payload.tier, billing_cycle=payload.billing_cycle, current_period_end=period_end
        )
        db.add(subscription)
    else:
        subscription.tier = payload.tier
        subscription.billing_cycle = payload.billing_cycle
        subscription.current_period_end = period_end

    # Whatever the user was asking for, an admin just acted on their plan directly --
    # a self-service request left pending after this would just be stale noise in the
    # accounts table's badge.
    pending_requests = (
        await db.scalars(
            select(SubscriptionUpgradeRequest).where(
                SubscriptionUpgradeRequest.user_id == user_id, SubscriptionUpgradeRequest.status == ApprovalStatus.pending
            )
        )
    ).all()
    for req in pending_requests:
        req.status = ApprovalStatus.approved
        req.resolved_at = datetime.utcnow()

    db.add(AuditLog(
        user_id=user_id,
        actor_user_id=admin.id,
        action="Cập nhật gói subscription",
        old_value=old_value,
        new_value=payload.tier.value,
        source=ActionSource.admin,
        approval=ApprovalStatus.approved,
        result="success",
    ))
    await db.commit()
    await db.refresh(subscription)
    return subscription


# ---- Stats ----


@router.get("/stats", response_model=AdminStatsOut)
async def get_stats(db: AsyncSession = Depends(get_db)):
    total_users = await db.scalar(select(func.count(User.id))) or 0
    total_transactions = await db.scalar(select(func.count(Transaction.id))) or 0
    total_agent_calls = await db.scalar(select(func.count(AgentLog.id))) or 0
    success_calls = await db.scalar(select(func.count(AgentLog.id)).where(AgentLog.status == AgentStatus.success)) or 0
    error_calls = await db.scalar(select(func.count(AgentLog.id)).where(AgentLog.status == AgentStatus.error)) or 0

    today_start = datetime.combine(date.today(), time.min)
    calls_today = await db.scalar(select(func.count(AgentLog.id)).where(AgentLog.created_at >= today_start)) or 0

    week_start = today_start - timedelta(days=6)
    recent_logs = (
        await db.scalars(select(AgentLog).where(AgentLog.created_at >= week_start))
    ).all()
    by_day: dict[str, dict[str, float]] = {}
    for i in range(7):
        day_key = (week_start + timedelta(days=i)).date().isoformat()
        by_day[day_key] = {"calls": 0, "errors": 0, "cost_usd": 0.0}
    errors_by_category_today: dict[str, int] = {}
    for log in recent_logs:
        if log.status == AgentStatus.error and log.created_at >= today_start:
            category = log.error_category or "other"
            errors_by_category_today[category] = errors_by_category_today.get(category, 0) + 1
        day_key = log.created_at.date().isoformat()
        if day_key in by_day:
            by_day[day_key]["calls"] += 1
            if log.status == AgentStatus.error:
                by_day[day_key]["errors"] += 1
            if log.cost_usd:
                by_day[day_key]["cost_usd"] += log.cost_usd

    # Latency percentiles over the last settings.latency_window_minutes — a time
    # window, not all-time history, so a real recent degradation isn't diluted into
    # invisibility by months of past-fine calls (same window the latency_p95_spike
    # alert in alerts.py uses, so the two can't silently disagree).
    recent_latencies = await recent_agent_latencies_ms(db)
    avg_latency = sum(recent_latencies) / len(recent_latencies) if recent_latencies else None

    # Cost — only summed from logs whose model had a known price (compute_cost_usd
    # already returns None, never a guess, for unpriced models).
    cost_today = await db.scalar(
        select(func.sum(AgentLog.cost_usd)).where(AgentLog.created_at >= today_start, AgentLog.cost_usd.is_not(None))
    )
    cost_total = await db.scalar(select(func.sum(AgentLog.cost_usd)).where(AgentLog.cost_usd.is_not(None)))
    any_cost_known_today = await db.scalar(
        select(func.count(AgentLog.id)).where(AgentLog.created_at >= today_start, AgentLog.cost_usd.is_not(None))
    )
    any_cost_known_total = await db.scalar(select(func.count(AgentLog.id)).where(AgentLog.cost_usd.is_not(None)))

    # Feedback — only AI messages carry a rating; rate is out of all AI messages sent,
    # most of which will be unrated since giving feedback is optional.
    total_ai_messages = await db.scalar(select(func.count(ChatMessage.id)).where(ChatMessage.role == ChatRole.ai)) or 0
    feedback_up = (
        await db.scalar(
            select(func.count(ChatMessage.id)).where(ChatMessage.role == ChatRole.ai, ChatMessage.feedback == "up")
        )
        or 0
    )
    feedback_down = (
        await db.scalar(
            select(func.count(ChatMessage.id)).where(ChatMessage.role == ChatRole.ai, ChatMessage.feedback == "down")
        )
        or 0
    )

    database_online = await check_database(db)

    return AdminStatsOut(
        total_users=total_users,
        total_transactions=total_transactions,
        total_agent_calls=total_agent_calls,
        agent_calls_today=calls_today,
        tool_success_rate=round((success_calls / total_agent_calls) * 100, 1) if total_agent_calls else 0.0,
        avg_latency_ms=round(avg_latency, 0) if avg_latency is not None else None,
        latency_p50_ms=latency_percentile(recent_latencies, 0.50),
        latency_p95_ms=latency_percentile(recent_latencies, 0.95),
        latency_p99_ms=latency_percentile(recent_latencies, 0.99),
        error_rate=round((error_calls / total_agent_calls) * 100, 1) if total_agent_calls else 0.0,
        calls_by_day=[
            AgentCallsByDay(day=k, calls=int(v["calls"]), errors=int(v["errors"]), cost_usd=round(v["cost_usd"], 4))
            for k, v in by_day.items()
        ],
        errors_by_category_today=errors_by_category_today,
        api_status="online" if database_online else "degraded",
        ai_model_status=await check_llm_status(),
        circuit_state=circuit_state().value,
        ai_model_name=resolved_llm_model_name(),
        database_status="online" if database_online else "offline",
        cost_today_usd=round(cost_today, 4) if any_cost_known_today else None,
        cost_total_usd=round(cost_total, 4) if any_cost_known_total else None,
        feedback_up=feedback_up,
        feedback_down=feedback_down,
        feedback_rate=round(((feedback_up + feedback_down) / total_ai_messages) * 100, 1) if total_ai_messages else 0.0,
    )


@router.get("/tool-stats", response_model=list[ToolStatOut])
async def get_tool_stats(db: AsyncSession = Depends(get_db)):
    """Per-tool reliability — real latency/success from AgentToolCall rows (captured via
    a LangChain callback on every chat turn), not inferred from AgentLog's flat text."""
    stmt = (
        select(
            AgentToolCall.tool_name,
            func.count(AgentToolCall.id).label("call_count"),
            func.sum(cast(AgentToolCall.success, Integer)).label("success_count"),
            func.avg(AgentToolCall.duration_ms).label("avg_duration_ms"),
        )
        .group_by(AgentToolCall.tool_name)
        .order_by(func.count(AgentToolCall.id).desc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        ToolStatOut(
            tool_name=name,
            call_count=call_count,
            success_count=success_count or 0,
            success_rate=round(((success_count or 0) / call_count) * 100, 1) if call_count else 0.0,
            avg_duration_ms=round(avg_duration_ms, 1) if avg_duration_ms is not None else 0.0,
        )
        for name, call_count, success_count, avg_duration_ms in rows
    ]


# ---- System & User Monitoring ----


_USER_METRICS_MAX_PERIODS: dict[str, int] = {"day": 90, "week": 26, "month": 24}


@router.get("/user-metrics", response_model=UserMetricsOut)
async def get_user_metrics_endpoint(
    granularity: Literal["day", "week", "month"] = "day", periods: int = 30, db: AsyncSession = Depends(get_db)
):
    """New/active users bucketed by day, week, or calendar month, plus 7d/30d active
    counts and never-active (registered but zero transactions/chat ever) — all real,
    computed straight from users/transactions/chat_messages. No login-timestamp column
    exists, so "active" = did something that day. Week/month active counts are distinct
    users per bucket, not a sum of daily counts, so a user active on several days in the
    same bucket is still only counted once."""
    capped = max(1, min(periods, _USER_METRICS_MAX_PERIODS[granularity]))
    return await get_user_metrics(db, granularity=granularity, periods=capped)


@router.get("/feature-usage", response_model=FeatureUsageOut)
async def get_feature_usage_endpoint(db: AsyncSession = Depends(get_db)):
    """Which features get used, ranked by real row counts across the tables each
    feature writes to (transaction source, chat messages, budgets, goals, ...)."""
    return await get_feature_usage(db)


@router.get("/revenue", response_model=RevenueMockOut)
async def get_revenue_endpoint(db: AsyncSession = Depends(get_db)):
    """Mock revenue/subscription view — the app has no real billing system yet, so this
    is deterministic demo data derived from the real user count, clearly flagged
    is_mock=true. Replace with real billing data once subscriptions exist."""
    return await get_mock_revenue(db)


# ---- AI Oversight ----


@router.get("/ai-oversight", response_model=AiOversightOut)
async def get_ai_oversight(db: AsyncSession = Depends(get_db)):
    """Aggregate AI trust/quality signals for the 'Giám sát AI' admin page — auto-
    classification oversight, HITL approval trust, tool health trend, feedback trend,
    cost projection. Deliberately all counts/rates, never a per-user browsable list of
    transaction content — see AiOversightOut's docstring for why."""
    today = date.today()
    today_start = datetime.combine(today, time.min)
    week_start = today_start - timedelta(days=6)

    # -- Auto-classification oversight (src/services/categorization.py call sites) --
    classification_rows = (
        await db.execute(
            select(Transaction.classification_status, func.count(Transaction.id))
            .where(Transaction.classification_status.is_not(None))
            .group_by(Transaction.classification_status)
        )
    ).all()
    classification_counts = dict(classification_rows)
    needs_review_count = classification_counts.get(ClassificationStatus.needs_review, 0)
    classified_count = classification_counts.get(ClassificationStatus.classified, 0)

    avg_confidence = await db.scalar(
        select(func.avg(Transaction.classification_confidence)).where(
            Transaction.classification_confidence.is_not(None)
        )
    )

    needs_review_source_rows = (
        await db.execute(
            select(Transaction.source, func.count(Transaction.id))
            .where(Transaction.classification_status == ClassificationStatus.needs_review)
            .group_by(Transaction.source)
        )
    ).all()
    needs_review_by_source = [
        ProposalTypeCount(type=source.value, count=count) for source, count in needs_review_source_rows
    ]

    # -- HITL proposal trust (source=ai_agent only — direct user/admin writes aren't
    # "proposals" in this sense) --
    proposal_rows = (
        await db.execute(
            select(AuditLog.approval, func.count(AuditLog.id))
            .where(AuditLog.source == ActionSource.ai_agent)
            .group_by(AuditLog.approval)
        )
    ).all()
    proposal_counts = dict(proposal_rows)
    proposals_approved = proposal_counts.get(ApprovalStatus.approved, 0)
    proposals_rejected = proposal_counts.get(ApprovalStatus.rejected, 0)
    proposals_pending = proposal_counts.get(ApprovalStatus.pending, 0)
    proposals_total = proposals_approved + proposals_rejected + proposals_pending
    decided = proposals_approved + proposals_rejected
    approval_rate = round((proposals_approved / decided) * 100, 1) if decided else None

    payload_rows = (
        await db.scalars(
            select(AuditLog.action_payload).where(
                AuditLog.source == ActionSource.ai_agent, AuditLog.action_payload.is_not(None)
            )
        )
    ).all()
    type_counter: dict[str, int] = {}
    for raw_payload in payload_rows:
        try:
            proposal_type = json.loads(raw_payload).get("type", "unknown")
        except (json.JSONDecodeError, AttributeError):
            proposal_type = "unknown"
        type_counter[proposal_type] = type_counter.get(proposal_type, 0) + 1
    proposals_by_type = [
        ProposalTypeCount(type=t, count=c) for t, c in sorted(type_counter.items(), key=lambda kv: -kv[1])
    ]

    # -- Tool health trend (7 days, aggregated across every tool) --
    tool_calls_week = (await db.scalars(select(AgentToolCall).where(AgentToolCall.created_at >= week_start))).all()
    tool_health_by_day: dict[str, dict[str, int]] = {
        (week_start + timedelta(days=i)).date().isoformat(): {"calls": 0, "failures": 0} for i in range(7)
    }
    for call in tool_calls_week:
        day_key = call.created_at.date().isoformat()
        if day_key in tool_health_by_day:
            tool_health_by_day[day_key]["calls"] += 1
            if not call.success:
                tool_health_by_day[day_key]["failures"] += 1
    tool_health_trend = [
        ToolHealthTrendDay(day=k, calls=v["calls"], failures=v["failures"]) for k, v in tool_health_by_day.items()
    ]

    failing_stmt = (
        select(
            AgentToolCall.tool_name,
            func.count(AgentToolCall.id).label("call_count"),
            func.sum(cast(AgentToolCall.success, Integer)).label("success_count"),
            func.avg(AgentToolCall.duration_ms).label("avg_duration_ms"),
        )
        .group_by(AgentToolCall.tool_name)
        .having(func.sum(cast(AgentToolCall.success, Integer)) < func.count(AgentToolCall.id))
        .order_by((func.count(AgentToolCall.id) - func.sum(cast(AgentToolCall.success, Integer))).desc())
        .limit(5)
    )
    top_failing_tools = [
        ToolStatOut(
            tool_name=name,
            call_count=call_count,
            success_count=success_count or 0,
            success_rate=round(((success_count or 0) / call_count) * 100, 1) if call_count else 0.0,
            avg_duration_ms=round(avg_duration_ms, 1) if avg_duration_ms is not None else 0.0,
        )
        for name, call_count, success_count, avg_duration_ms in (await db.execute(failing_stmt)).all()
    ]

    slowest_stmt = (
        select(
            AgentToolCall.tool_name,
            func.count(AgentToolCall.id).label("call_count"),
            func.sum(cast(AgentToolCall.success, Integer)).label("success_count"),
            func.avg(AgentToolCall.duration_ms).label("avg_duration_ms"),
        )
        .group_by(AgentToolCall.tool_name)
        .order_by(func.avg(AgentToolCall.duration_ms).desc())
        .limit(5)
    )
    slowest_tools = [
        ToolStatOut(
            tool_name=name,
            call_count=call_count,
            success_count=success_count or 0,
            success_rate=round(((success_count or 0) / call_count) * 100, 1) if call_count else 0.0,
            avg_duration_ms=round(avg_duration_ms, 1) if avg_duration_ms is not None else 0.0,
        )
        for name, call_count, success_count, avg_duration_ms in (await db.execute(slowest_stmt)).all()
    ]

    recent_failures = (
        await db.scalars(
            select(AgentToolCall)
            .where(AgentToolCall.success.is_(False))
            .order_by(AgentToolCall.created_at.desc())
            .limit(10)
        )
    ).all()
    recent_tool_failures = [
        ToolFailureSample(
            tool_name=c.tool_name,
            error_message=(c.error_message or "Không rõ lỗi")[:MAX_ERROR_MESSAGE_LEN],
            error_category=c.error_category,
            created_at=c.created_at,
        )
        for c in recent_failures
    ]

    # -- Feedback trend (7 days) --
    feedback_msgs = (
        await db.scalars(
            select(ChatMessage).where(
                ChatMessage.role == ChatRole.ai,
                ChatMessage.created_at >= week_start,
                ChatMessage.feedback.is_not(None),
            )
        )
    ).all()
    feedback_by_day: dict[str, dict[str, int]] = {
        (week_start + timedelta(days=i)).date().isoformat(): {"up": 0, "down": 0} for i in range(7)
    }
    for msg in feedback_msgs:
        day_key = msg.created_at.date().isoformat()
        if day_key in feedback_by_day and msg.feedback in ("up", "down"):
            feedback_by_day[day_key][msg.feedback] += 1
    feedback_trend = [FeedbackTrendDay(day=k, up=v["up"], down=v["down"]) for k, v in feedback_by_day.items()]

    # -- Cost projection: linear extrapolation from month-to-date spend, never a
    # promise, just a "on pace for" signal --
    month_start_date = today.replace(day=1)
    month_start_dt = datetime.combine(month_start_date, time.min)
    month_cost = await db.scalar(
        select(func.sum(AgentLog.cost_usd)).where(
            AgentLog.created_at >= month_start_dt, AgentLog.cost_usd.is_not(None)
        )
    )
    any_cost_known_month = await db.scalar(
        select(func.count(AgentLog.id)).where(
            AgentLog.created_at >= month_start_dt, AgentLog.cost_usd.is_not(None)
        )
    )
    days_elapsed = (today - month_start_date).days + 1
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    month_to_date_cost_usd = round(month_cost, 4) if any_cost_known_month else None
    projected_month_cost_usd = (
        round(month_cost / days_elapsed * days_in_month, 4)
        if any_cost_known_month and days_elapsed > 0
        else None
    )

    # -- RAG (search_knowledge + research_web) effectiveness — all-time, same low-volume
    # reasoning as proposals above. A zero-result call is still a *successful*
    # AgentToolCall, so this is the only signal for "did retrieval find anything" and
    # "which real queries came up empty", not just "did the tool crash". Split by tool
    # since the two fail for different reasons: search_knowledge empty = knowledge-base
    # content gap, research_web empty = sourcing/API/quota issue. --
    rag_rows = (await db.scalars(select(RagQueryLog))).all()
    rag_query_count = len(rag_rows)
    rag_zero_result_count = sum(1 for r in rag_rows if r.result_count == 0)
    rag_zero_result_rate = round((rag_zero_result_count / rag_query_count) * 100, 1) if rag_query_count else None

    rag_by_tool_counts: dict[str, dict[str, int]] = {}
    for r in rag_rows:
        bucket = rag_by_tool_counts.setdefault(r.tool_name, {"query_count": 0, "zero_result_count": 0})
        bucket["query_count"] += 1
        if r.result_count == 0:
            bucket["zero_result_count"] += 1
    rag_by_tool = [
        RagToolBreakdown(
            tool_name=tool_name,
            query_count=counts["query_count"],
            zero_result_count=counts["zero_result_count"],
            zero_result_rate=round((counts["zero_result_count"] / counts["query_count"]) * 100, 1),
        )
        for tool_name, counts in sorted(rag_by_tool_counts.items())
    ]

    # Cited-doc stats are scoped to search_knowledge only — research_web citations are
    # arbitrary URLs, not the fixed knowledge_base/*.md corpus, so mixing them into a
    # "never cited" comparison would be meaningless.
    cited_title_counter: dict[str, int] = {}
    for r in rag_rows:
        if r.tool_name != "search_knowledge" or not r.cited_titles:
            continue
        for title in r.cited_titles.split("; "):
            cited_title_counter[title] = cited_title_counter.get(title, 0) + 1
    rag_top_cited_docs = [
        ProposalTypeCount(type=title, count=count)
        for title, count in sorted(cited_title_counter.items(), key=lambda kv: -kv[1])[:5]
    ]

    rag_never_cited_docs: list[str] = []
    knowledge_dir = Path(get_settings().knowledge_base_dir)
    if knowledge_dir.is_dir():
        for doc_path in sorted(knowledge_dir.glob("*.md")):
            text = doc_path.read_text(encoding="utf-8").strip()
            first_line = text.splitlines()[0] if text else doc_path.stem
            title = first_line.lstrip("#").strip() or doc_path.stem
            if title not in cited_title_counter:
                rag_never_cited_docs.append(title)

    recent_zero_result_rows = (
        await db.scalars(
            select(RagQueryLog)
            .where(RagQueryLog.result_count == 0)
            .order_by(RagQueryLog.created_at.desc())
            .limit(10)
        )
    ).all()
    rag_recent_zero_result_queries = [
        RagZeroResultQuery(tool_name=r.tool_name, query=r.query, created_at=r.created_at)
        for r in recent_zero_result_rows
    ]

    return AiOversightOut(
        needs_review_count=needs_review_count,
        classified_count=classified_count,
        classification_avg_confidence=round(avg_confidence, 2) if avg_confidence is not None else None,
        needs_review_by_source=needs_review_by_source,
        proposals_total=proposals_total,
        proposals_approved=proposals_approved,
        proposals_rejected=proposals_rejected,
        proposals_pending=proposals_pending,
        approval_rate=approval_rate,
        proposals_by_type=proposals_by_type,
        tool_health_trend=tool_health_trend,
        top_failing_tools=top_failing_tools,
        slowest_tools=slowest_tools,
        recent_tool_failures=recent_tool_failures,
        feedback_trend=feedback_trend,
        month_to_date_cost_usd=month_to_date_cost_usd,
        projected_month_cost_usd=projected_month_cost_usd,
        rag_query_count=rag_query_count,
        rag_zero_result_count=rag_zero_result_count,
        rag_zero_result_rate=rag_zero_result_rate,
        rag_by_tool=rag_by_tool,
        rag_top_cited_docs=rag_top_cited_docs,
        rag_never_cited_docs=rag_never_cited_docs,
        rag_recent_zero_result_queries=rag_recent_zero_result_queries,
    )


# ---- Human review ----


@router.get("/review-queue", response_model=ReviewQueueOut)
async def get_review_queue(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin_roles(AdminRole.super_admin, AdminRole.reviewer, AdminRole.read_only)),
):
    transactions = (
        await db.scalars(
            select(Transaction)
            .where(Transaction.classification_status == ClassificationStatus.needs_review)
            .order_by(Transaction.created_at)
            .limit(200)
        )
    ).all()
    categories = (
        await db.scalars(select(Category).where(Category.user_id.is_(None)).order_by(Category.type, Category.name))
    ).all()
    return ReviewQueueOut(
        items=[
            ReviewQueueItemOut(
                id=tx.id,
                user_ref=_user_ref(tx.user_id) or "unknown",
                tx_date=tx.tx_date,
                description_masked=_mask_sensitive_text(tx.description),
                type=tx.type,
                amount=tx.amount,
                source=tx.source,
                classification_confidence=tx.classification_confidence,
                current_category_id=tx.category_id,
                created_at=tx.created_at,
            )
            for tx in transactions
        ],
        categories=[ReviewCategoryOut.model_validate(c, from_attributes=True) for c in categories],
    )


@router.post("/review-queue/{transaction_id}/resolve", response_model=ReviewQueueItemOut)
async def resolve_review_item(
    transaction_id: int,
    payload: ReviewDecisionRequest,
    db: AsyncSession = Depends(get_db),
    reviewer: User = Depends(require_admin_roles(AdminRole.super_admin, AdminRole.reviewer)),
):
    tx = await db.scalar(select(Transaction).where(Transaction.id == transaction_id).with_for_update())
    if tx is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy giao dịch")
    if tx.classification_status != ClassificationStatus.needs_review:
        raise HTTPException(status_code=409, detail="Mục này đã được reviewer khác xử lý")
    category = await db.get(Category, payload.category_id)
    if category is None or category.user_id is not None or category.type != tx.type:
        raise HTTPException(status_code=422, detail="Danh mục chung không hợp lệ hoặc không khớp loại giao dịch")

    old_category_id = tx.category_id
    tx.category_id = category.id
    tx.classification_status = ClassificationStatus.classified
    db.add(AuditLog(
        user_id=tx.user_id,
        actor_user_id=reviewer.id,
        action="Duyệt phân loại giao dịch bởi AI",
        old_value=json.dumps({"transaction_id": tx.id, "category_id": old_category_id}),
        new_value=json.dumps({"transaction_id": tx.id, "category_id": category.id, "category": category.name}, ensure_ascii=False),
        source=ActionSource.admin,
        approval=ApprovalStatus.approved,
        result="success",
        review_notes=payload.notes,
    ))
    await db.commit()
    await db.refresh(tx)
    return ReviewQueueItemOut(
        id=tx.id,
        user_ref=_user_ref(tx.user_id) or "unknown",
        tx_date=tx.tx_date,
        description_masked=_mask_sensitive_text(tx.description),
        type=tx.type,
        amount=tx.amount,
        source=tx.source,
        classification_confidence=tx.classification_confidence,
        current_category_id=tx.category_id,
        created_at=tx.created_at,
    )


# ---- Operations ----


@router.get("/ops-status", response_model=OpsStatusOut)
async def get_ops_status(db: AsyncSession = Depends(get_db)):
    alerts = [OpsAlertOut(**row) for row in await evaluate_ops_alerts(db)]
    return OpsStatusOut(
        alerts=alerts,
        active_count=sum(a.status in {"warning", "critical"} for a in alerts),
        email_configured=bool(get_settings().admin_alert_email),
        checked_at=datetime.now(),
    )


@router.get("/alert-history", response_model=list[AlertHistoryOut])
async def list_alert_history(db: AsyncSession = Depends(get_db)):
    rows = (await db.scalars(select(AlertHistory).order_by(AlertHistory.created_at.desc()).limit(50))).all()
    return rows


@router.get("/system-settings/chat-enabled", response_model=ChatEnabledOut)
async def get_chat_enabled(db: AsyncSession = Depends(get_db)):
    setting = await db.get(SystemSetting, CHAT_ENABLED_KEY)
    if setting is None:
        return ChatEnabledOut(chat_enabled=True)
    updated_by = await db.get(User, setting.updated_by_user_id) if setting.updated_by_user_id else None
    disabled_reason = None
    if setting.value != "true":
        disabled_reason = await get_setting(db, CHAT_DISABLED_REASON_KEY, default=CHAT_DISABLED_REASON_MANUAL)
    return ChatEnabledOut(
        chat_enabled=setting.value == "true",
        updated_at=setting.updated_at,
        updated_by_email=updated_by.email if updated_by else None,
        disabled_reason=disabled_reason,
    )


@router.patch("/system-settings/chat-enabled", response_model=ChatEnabledOut)
async def update_chat_enabled(
    payload: ChatEnabledUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin_roles(AdminRole.super_admin)),
):
    """A kill switch, not a config tweak — deliberately super_admin-only and audit-
    logged, same trust level as changing another user's role."""
    old_value = await get_setting(db, CHAT_ENABLED_KEY, default="true")
    new_value = "true" if payload.chat_enabled else "false"
    setting = await set_setting(db, CHAT_ENABLED_KEY, new_value, admin.id)
    # A human explicitly touching the switch always means "manual" from here on,
    # whichever direction — overwrites any prior auto:cost_limit reason so the next
    # auto-disable (if any) reads as its own fresh event, not a stale label.
    await set_setting(db, CHAT_DISABLED_REASON_KEY, CHAT_DISABLED_REASON_MANUAL, admin.id)
    db.add(AuditLog(
        actor_user_id=admin.id,
        action="Bật/tắt AI chat (kill switch)",
        old_value=old_value,
        new_value=new_value,
        source=ActionSource.admin,
        approval=ApprovalStatus.approved,
        result="success",
    ))
    await db.commit()
    await db.refresh(setting)
    return ChatEnabledOut(
        chat_enabled=payload.chat_enabled, updated_at=setting.updated_at, updated_by_email=admin.email,
        disabled_reason=CHAT_DISABLED_REASON_MANUAL if not payload.chat_enabled else None,
    )


@router.get("/system-settings/cost-circuit-breaker", response_model=CostCircuitBreakerOut)
async def get_cost_circuit_breaker(db: AsyncSession = Depends(get_db)):
    today_start = datetime.combine(date.today(), time.min)
    daily_cost = await db.scalar(
        select(func.sum(AgentLog.cost_usd)).where(
            AgentLog.created_at >= today_start, AgentLog.cost_usd.is_not(None),
        )
    )
    return CostCircuitBreakerOut(limit_usd=await get_daily_cost_circuit_breaker(db), daily_cost_usd=daily_cost or 0.0)


@router.patch("/system-settings/cost-circuit-breaker", response_model=CostCircuitBreakerOut)
async def update_cost_circuit_breaker(
    payload: CostCircuitBreakerUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin_roles(AdminRole.super_admin)),
):
    """Sets the USD/day ceiling that auto-disables AI chat (src/services/alerts.py's
    scheduler checks it every tick) — super_admin-only and audit-logged, same trust
    level as the kill switch itself since this configures when it fires automatically."""
    old_value = await get_daily_cost_circuit_breaker(db)
    new_value = "" if payload.limit_usd is None else str(payload.limit_usd)
    await set_setting(db, DAILY_COST_CIRCUIT_BREAKER_KEY, new_value, admin.id)
    db.add(AuditLog(
        actor_user_id=admin.id,
        action="Đổi ngưỡng tự động tắt AI chat theo chi phí",
        old_value=f"${old_value:.2f}" if old_value is not None else "Chưa cấu hình",
        new_value=f"${payload.limit_usd:.2f}" if payload.limit_usd is not None else "Chưa cấu hình",
        source=ActionSource.admin,
        approval=ApprovalStatus.approved,
        result="success",
    ))
    await db.commit()
    today_start = datetime.combine(date.today(), time.min)
    daily_cost = await db.scalar(
        select(func.sum(AgentLog.cost_usd)).where(
            AgentLog.created_at >= today_start, AgentLog.cost_usd.is_not(None),
        )
    )
    return CostCircuitBreakerOut(limit_usd=payload.limit_usd, daily_cost_usd=daily_cost or 0.0)


# ---- Logs ----


@router.get("/audit-logs", response_model=list[AdminAuditLogOut])
async def list_audit_logs(approval: ApprovalStatus | None = None, db: AsyncSession = Depends(get_db)):
    subject = aliased(User)
    actor = aliased(User)
    stmt = (
        select(AuditLog, subject.email, actor.email)
        .outerjoin(subject, AuditLog.user_id == subject.id)
        .outerjoin(actor, AuditLog.actor_user_id == actor.id)
    )
    if approval is not None:
        stmt = stmt.where(AuditLog.approval == approval)
    stmt = stmt.order_by(AuditLog.created_at.desc())
    result = await db.execute(stmt)
    return [
        AdminAuditLogOut(
            id=log.id, user_id=log.user_id, user_email=_mask_email(subject_email),
            actor_user_id=log.actor_user_id, actor_email=_mask_email(actor_email), action=log.action,
            old_value=log.old_value, new_value=log.new_value, source=log.source,
            approval=log.approval, result=log.result, review_notes=log.review_notes, created_at=log.created_at,
        )
        for log, subject_email, actor_email in result.all()
    ]


@router.get("/agent-logs", response_model=list[AgentLogOut])
async def list_agent_logs(
    status: AgentStatus | None = None, flagged_injection: bool | None = None, db: AsyncSession = Depends(get_db)
):
    stmt = select(AgentLog)
    if status is not None:
        stmt = stmt.where(AgentLog.status == status)
    if flagged_injection is not None:
        stmt = stmt.where(AgentLog.flagged_injection == flagged_injection)
    stmt = stmt.order_by(AgentLog.created_at.desc()).limit(200)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/agent-logs/{log_id}", response_model=AgentLogDetailOut)
async def get_agent_log_detail(log_id: int, db: AsyncSession = Depends(get_db)):
    log = await db.scalar(
        select(AgentLog).where(AgentLog.id == log_id).options(selectinload(AgentLog.tool_call_details))
    )
    if log is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy agent trace")
    base = AgentLogOut.model_validate(log).model_dump()
    base["error_message"] = _mask_sensitive_text(log.error_message) or None
    return AgentLogDetailOut(
        **base,
        user_ref=_user_ref(log.user_id),
        tool_call_details=[
            AgentToolCallOut(
                id=call.id,
                tool_name=call.tool_name,
                duration_ms=call.duration_ms,
                success=call.success,
                error_message=_mask_sensitive_text(call.error_message) or None,
                created_at=call.created_at,
            )
            for call in log.tool_call_details
        ],
    )


# ---- Demo data ----


@router.get("/demo-data/status", response_model=DemoDataStatus)
async def get_demo_data_status(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin_roles(AdminRole.super_admin)),
):
    return await demo_data_status(db)


@router.post("/demo-data/seed", response_model=DemoDataResult)
async def seed_demo_data_endpoint(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin_roles(AdminRole.super_admin)),
):
    return await seed_demo_data(db)


@router.post("/demo-data/reset")
async def reset_demo_data_endpoint(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin_roles(AdminRole.super_admin)),
):
    counts = await reset_demo_data(db)
    db.add(AuditLog(
        actor_user_id=admin.id,
        action="Reset dữ liệu demo",
        new_value=json.dumps(counts),
        source=ActionSource.admin,
        approval=ApprovalStatus.approved,
        result="success",
    ))
    await db.commit()
    return {"deleted": counts}
    OpsAlertOut,
    OpsStatusOut,
    ReviewCategoryOut,
    ReviewDecisionRequest,
    ReviewQueueItemOut,
    ReviewQueueOut,
