"""Admin-toggleable runtime config (src/db/models.py SystemSetting) — checked live
on every request that cares, unlike Settings (.env), which only takes effect on
redeploy. A missing key means "never overridden": callers must fail open to normal
behavior, never fail closed, so the absence of a row can never accidentally disable
something."""

from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import SystemSetting

CHAT_ENABLED_KEY = "chat_enabled"
# Set alongside chat_enabled whenever it's turned off, so the admin UI can distinguish
# "an admin clicked the kill switch" from "the cost circuit breaker tripped it" — same
# boolean state, very different story for whoever opens the ops page next.
CHAT_DISABLED_REASON_KEY = "chat_disabled_reason"
CHAT_DISABLED_REASON_MANUAL = "manual"
CHAT_DISABLED_REASON_COST_LIMIT = "auto:cost_limit"
# Admin-set USD/day ceiling that auto-disables chat when crossed — separate from
# daily_ai_cost_alert_threshold_usd (.env, email-only warning). Unlike that one this is
# a SystemSetting (live-adjustable, no redeploy) and, per the fail-open rule below,
# unset means the circuit breaker is off entirely — auto-disabling AI chat for every
# user is a significant action, so it must be an admin opt-in, never a silent default.
DAILY_COST_CIRCUIT_BREAKER_KEY = "daily_cost_circuit_breaker_usd"


async def get_setting(db: AsyncSession, key: str, default: str) -> str:
    row = await db.get(SystemSetting, key)
    return row.value if row is not None else default


async def set_setting(db: AsyncSession, key: str, value: str, updated_by_user_id: int | None) -> SystemSetting:
    row = await db.get(SystemSetting, key)
    if row is None:
        row = SystemSetting(key=key, value=value, updated_by_user_id=updated_by_user_id)
        db.add(row)
    else:
        row.value = value
        row.updated_by_user_id = updated_by_user_id
    return row


async def is_chat_enabled(db: AsyncSession) -> bool:
    return await get_setting(db, CHAT_ENABLED_KEY, default="true") == "true"


async def get_chat_disabled_reason(db: AsyncSession) -> str | None:
    """None when chat is enabled. Otherwise CHAT_DISABLED_REASON_MANUAL (an admin's own
    choice — routes.py keeps this a hard stop, since a human explicitly wanted chat
    off) or CHAT_DISABLED_REASON_COST_LIMIT (the cost circuit breaker tripped — routes.py
    treats this as a signal to fall back to the cheaper provider instead of a hard
    stop, rather than fully losing the feature for every user)."""
    if await is_chat_enabled(db):
        return None
    return await get_setting(db, CHAT_DISABLED_REASON_KEY, default=CHAT_DISABLED_REASON_MANUAL)


async def get_daily_cost_circuit_breaker(db: AsyncSession) -> float | None:
    """None means the circuit breaker isn't configured — fail open, same as every
    other SystemSetting default in this module."""
    raw = await get_setting(db, DAILY_COST_CIRCUIT_BREAKER_KEY, default="")
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None
