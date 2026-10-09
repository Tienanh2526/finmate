"""Threshold-based ops alerting — the piece admin observability was missing entirely:
without this, a dead DB or a spiking error rate is only visible if someone happens to
open /admin/dashboard. Runs on the same in-process scheduler pattern as
src/services/scheduler.py (see main.py's lifespan), checking each condition and
emailing the configured admin address on a state *transition* (not on every tick, so a
still-broken dependency doesn't re-send every interval_seconds)."""

import asyncio
import logging
from datetime import date, datetime, time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db.base import AsyncSessionLocal
from src.db.models import (
    ActionSource,
    AgentLog,
    AgentStatus,
    AlertHistory,
    ApprovalStatus,
    AuditLog,
    ClassificationStatus,
    Transaction,
)
from src.services.email import send_email_sync
from src.services.health import check_database, check_llm_status, latency_percentile, recent_agent_latencies_ms
from src.services.system_settings import (
    CHAT_DISABLED_REASON_COST_LIMIT,
    CHAT_DISABLED_REASON_KEY,
    CHAT_ENABLED_KEY,
    get_daily_cost_circuit_breaker,
    is_chat_enabled,
    set_setting,
)

logger = logging.getLogger(__name__)

# Per-process de-dupe: only fire when a condition transitions from clear -> breaching,
# and only clear it once the condition actually recovers. A single backend process runs
# the scheduler, so in-memory state is sufficient — no need for a DB table.
_active_alerts: set[str] = set()

ERROR_RATE_WINDOW = 20  # most recent agent_logs rows to compute a rolling error rate from


async def _recent_error_rate(db: AsyncSession) -> float | None:
    """None when there isn't enough recent activity to judge — never divide by zero,
    never report a rate off a single fluky call."""
    recent_statuses = (
        await db.scalars(select(AgentLog.status).order_by(AgentLog.created_at.desc()).limit(ERROR_RATE_WINDOW))
    ).all()
    if len(recent_statuses) < 5:
        return None
    errors = sum(1 for s in recent_statuses if s == AgentStatus.error)
    return errors / len(recent_statuses) * 100


async def evaluate_ops_alerts(db: AsyncSession) -> list[dict]:
    """Single source of truth for the admin status page and email scheduler."""
    settings = get_settings()
    today_start = datetime.combine(date.today(), time.min)
    # Same time-windowed query + percentile math the admin dashboard uses (see
    # latency_window_minutes in config.py) — a fixed call count would make this alert's
    # meaning drift with traffic volume instead of staying "the last N minutes".
    p95 = latency_percentile(await recent_agent_latencies_ms(db), 0.95)
    daily_cost = await db.scalar(
        select(func.sum(AgentLog.cost_usd)).where(
            AgentLog.created_at >= today_start,
            AgentLog.cost_usd.is_not(None),
        )
    )
    backlog = await db.scalar(
        select(func.count(Transaction.id)).where(
            Transaction.classification_status == ClassificationStatus.needs_review
        )
    ) or 0
    error_rate = await _recent_error_rate(db)

    def threshold_status(value: float | int | None, threshold: float | int) -> str:
        if value is None:
            return "unknown"
        if value >= threshold:
            return "critical"
        if value >= threshold * 0.8:
            return "warning"
        return "normal"

    database_online = await check_database(db)
    llm_online = await check_llm_status() == "online"
    return [
        {
            "key": "database_offline", "label": "Database", "status": "normal" if database_online else "critical",
            "value": 1 if database_online else 0, "threshold": 1, "unit": "status",
            "message": "Kết nối cơ sở dữ liệu bình thường" if database_online else "Không thể kết nối cơ sở dữ liệu",
        },
        {
            "key": "missing_api_key", "label": "AI provider / API key", "status": "normal" if llm_online else "critical",
            "value": 1 if llm_online else 0, "threshold": 1, "unit": "status",
            "message": "AI provider sẵn sàng" if llm_online else "Thiếu API key hoặc provider chưa sẵn sàng",
        },
        {
            "key": "error_rate_spike", "label": "Tỉ lệ lỗi AI agent (gần đây)", "status": threshold_status(error_rate, settings.error_rate_alert_threshold),
            "value": round(error_rate, 1) if error_rate is not None else None,
            "threshold": settings.error_rate_alert_threshold, "unit": "%",
            "message": f"Tính trên {ERROR_RATE_WINDOW} lần gọi agent gần nhất (cần tối thiểu 5 mẫu) — khác với "
            "'Error rate' trên trang Tổng quan, vốn tính trên toàn bộ lịch sử.",
        },
        {
            "key": "latency_p95_spike", "label": "Latency P95", "status": threshold_status(p95, settings.latency_p95_alert_threshold_ms),
            "value": p95, "threshold": settings.latency_p95_alert_threshold_ms, "unit": "ms",
            "message": f"Tính trên {settings.latency_window_minutes} phút gần nhất",
        },
        {
            "key": "daily_cost_spike", "label": "AI cost hôm nay", "status": threshold_status(daily_cost, settings.daily_ai_cost_alert_threshold_usd),
            "value": round(daily_cost, 4) if daily_cost is not None else None,
            "threshold": settings.daily_ai_cost_alert_threshold_usd, "unit": "USD",
            "message": "Chỉ tính các model có cấu hình bảng giá",
        },
        {
            "key": "review_backlog", "label": "Review backlog", "status": threshold_status(backlog, settings.review_backlog_alert_threshold),
            "value": backlog, "threshold": settings.review_backlog_alert_threshold, "unit": "items",
            "message": "Giao dịch AI confidence thấp đang chờ người duyệt",
        },
    ]


async def _send_alert_email(subject: str, body: str) -> None:
    settings = get_settings()
    if not settings.admin_alert_email:
        logger.warning("Alert triggered but admin_alert_email is not configured: %s", subject)
        return
    try:
        await asyncio.to_thread(send_email_sync, settings.admin_alert_email, subject, body)
    except Exception:
        logger.error("Failed to send alert email: %s", subject, exc_info=True)


async def _record_transition(db: AsyncSession, alert: dict, event: str) -> None:
    db.add(
        AlertHistory(
            key=alert["key"],
            label=alert["label"],
            event=event,
            status=alert["status"],
            value=alert["value"],
            threshold=alert["threshold"],
            unit=alert["unit"],
            message=alert["message"],
        )
    )
    await db.commit()


async def _fire(db: AsyncSession, alert: dict, subject: str, body: str) -> None:
    key = alert["key"]
    if key in _active_alerts:
        return  # already firing — don't re-send every tick
    _active_alerts.add(key)
    logger.warning("ALERT firing: %s", subject)
    await _record_transition(db, alert, "fired")
    await _send_alert_email(subject, body)


async def _clear(db: AsyncSession, alert: dict) -> None:
    key = alert["key"]
    if key not in _active_alerts:
        return  # wasn't firing — nothing to clear, don't write a spurious history row
    _active_alerts.discard(key)
    await _record_transition(db, alert, "cleared")


async def _check_cost_circuit_breaker(db: AsyncSession, daily_cost: float | None) -> None:
    """Auto-disables AI chat when today's cost crosses an admin-set ceiling — the
    email alert above only warns, it never acts. Deliberately one-directional: once
    tripped, chat stays off until a human re-enables it from /admin/ops, even after
    cost drops back down (e.g. at midnight) — a spike worth auto-killing chat over is
    also worth a human actually looking at before traffic resumes, not a silent
    auto-recovery. Never disables chat that's already off (manually or previously
    auto-tripped), so it can't stomp an admin's own choice or double-fire."""
    if daily_cost is None:
        return
    limit = await get_daily_cost_circuit_breaker(db)
    if limit is None or daily_cost < limit:
        return
    if not await is_chat_enabled(db):
        return

    await set_setting(db, CHAT_ENABLED_KEY, "false", updated_by_user_id=None)
    await set_setting(db, CHAT_DISABLED_REASON_KEY, CHAT_DISABLED_REASON_COST_LIMIT, updated_by_user_id=None)
    db.add(AuditLog(
        actor_user_id=None,
        action="Tự động tắt AI chat (vượt ngân sách chi phí hàng ngày)",
        old_value="true",
        new_value="false",
        source=ActionSource.admin,
        approval=ApprovalStatus.approved,
        result="success",
    ))
    await db.commit()
    logger.warning("Cost circuit breaker tripped: daily_cost=%.4f >= limit=%.4f — AI chat auto-disabled", daily_cost, limit)
    await _send_alert_email(
        "[Finmate] AI chat đã TỰ ĐỘNG TẮT — vượt ngân sách chi phí",
        f"Chi phí AI hôm nay (${daily_cost:.4f}) đã vượt ngưỡng tự tắt (${limit:.2f}) cấu hình ở trang "
        "Vận hành. AI chat đã bị tắt cho toàn bộ người dùng để tránh phát sinh thêm chi phí — cần vào "
        "trang Vận hành để xem xét nguyên nhân rồi bật lại thủ công, hệ thống sẽ không tự bật lại.",
    )


async def check_and_send_alerts(db: AsyncSession) -> None:
    """Evaluate every threshold condition once. Safe to call on any schedule — each
    check is read-only and independent of the others."""
    for alert in await evaluate_ops_alerts(db):
        if alert["key"] == "daily_cost_spike":
            await _check_cost_circuit_breaker(db, alert["value"])
        if alert["status"] in {"normal", "unknown"}:
            await _clear(db, alert)
            continue
        await _fire(
            db,
            alert,
            f"[Finmate] {alert['label']} ở mức {alert['status']}",
            f"{alert['message']}. Giá trị: {alert['value']} {alert['unit']}; "
            f"ngưỡng: {alert['threshold']} {alert['unit']}.",
        )


async def alert_scheduler_loop(interval_seconds: int) -> None:
    """Runs forever until cancelled. Checks immediately on startup, then every
    interval_seconds — same shape as spending_pattern_scheduler_loop."""
    while True:
        try:
            async with AsyncSessionLocal() as session:
                await check_and_send_alerts(session)
        except Exception:
            logger.warning("Alert scheduler tick failed", exc_info=True)
        await asyncio.sleep(interval_seconds)
