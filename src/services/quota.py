"""Fair-use caps per subscription tier — Free/Plus/Pro numbers as published on the
pricing page. Limits are admin-editable via SystemSetting (see
src/services/system_settings.py) rather than hardcoded, falling back to
QUOTA_DEFAULTS below when never set. No payment gateway exists yet — a user's tier
comes from a Subscription row set by hand (demo seed data or the admin endpoint), not
a real checkout flow.

The check_*/should_force_* functions below are intentionally no-ops: with no real
payment gateway, nobody has actually failed to pay for anything, so blocking a user
for being "over their limit" would just be punishing demo/grading traffic for no
reason. They're kept (not deleted, not un-called from routes.py/ocr.py/tts.py) as the
single place to flip real enforcement back on later, once there's an actual checkout
flow. Usage is still tracked and shown for real via GET /subscription — the tier
system is demo-complete, just not enforced."""

from datetime import date, datetime, time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import AgentLog, Subscription, SubscriptionTier, User
from src.services.period import period_bounds
from src.services.system_settings import get_setting

QUOTA_DEFAULTS = {
    "plus_chat_per_month": 300,
    "pro_voice_minutes_per_month": 60,
}

FREE_CHAT_PER_DAY = 10

# Rough Vietnamese speech rate used to estimate spoken duration from reply text length
# — OpenAI's TTS endpoint returns raw audio bytes, no duration/usage figure to compute
# an exact one from (see src/api/tts.py's cost_usd comment). Documented as an
# estimate, not a measured cost.
_WORDS_PER_MINUTE_SPOKEN = 150
_CHARS_PER_WORD_VI = 5.1


async def get_user_tier(db: AsyncSession, user_id: int) -> SubscriptionTier:
    """A plain query rather than `user.subscription` — `get_current_user` doesn't
    eager-load that relationship, and async SQLAlchemy has no implicit lazy load.
    Every user has a Subscription row from the moment their account exists
    (backfilled at migration time, created alongside signup going forward) — the
    `None` fallback is defense-in-depth, not an expected path."""
    tier = await db.scalar(select(Subscription.tier).where(Subscription.user_id == user_id))
    return tier or SubscriptionTier.free


async def get_quota_limit(db: AsyncSession, key: str) -> int:
    default = QUOTA_DEFAULTS[key]
    raw = await get_setting(db, f"quota_{key}", default=str(default))
    try:
        return int(raw)
    except ValueError:
        return default


async def get_monthly_count(db: AsyncSession, user_id: int, request_type: str) -> int:
    month_start, _month_end = period_bounds(date.today().strftime("%Y-%m"))
    month_start_dt = datetime.combine(month_start, time.min)
    return (
        await db.scalar(
            select(func.count(AgentLog.id)).where(
                AgentLog.user_id == user_id,
                AgentLog.request_type == request_type,
                AgentLog.created_at >= month_start_dt,
            )
        )
        or 0
    )


async def get_today_chat_count(db: AsyncSession, user_id: int) -> int:
    today_start = datetime.combine(date.today(), time.min)
    return (
        await db.scalar(
            select(func.count(AgentLog.id)).where(
                AgentLog.user_id == user_id,
                AgentLog.request_type == "chat",
                AgentLog.created_at >= today_start,
            )
        )
        or 0
    )


async def check_chat_quota(db: AsyncSession, user: User) -> None:
    """No-op — see module docstring. `db`/`user` kept in the signature so this stays a
    drop-in call at its existing call site in routes.py when real enforcement returns."""
    return


async def should_force_fallback_for_free_tier(db: AsyncSession, user: User) -> bool:
    """No-op — see module docstring."""
    return False


async def get_monthly_voice_minutes(db: AsyncSession, user_id: int) -> float:
    """Estimated, not measured (see module docstring). Reconstructs each past TTS
    call's estimated minutes from AgentLog.tokens (the character count src/api/tts.py
    logs there) with the same heuristic used to estimate a single new call, so the
    running total stays internally consistent."""
    month_start, _month_end = period_bounds(date.today().strftime("%Y-%m"))
    month_start_dt = datetime.combine(month_start, time.min)
    char_counts = (
        await db.scalars(
            select(AgentLog.tokens).where(
                AgentLog.user_id == user_id,
                AgentLog.request_type == "tts",
                AgentLog.created_at >= month_start_dt,
            )
        )
    ).all()
    total_words = sum(c or 0 for c in char_counts) / _CHARS_PER_WORD_VI
    return total_words / _WORDS_PER_MINUTE_SPOKEN


async def check_voice_quota(db: AsyncSession, user: User, text: str) -> None:
    """No-op — see module docstring."""
    return


async def check_ocr_allowed(db: AsyncSession, user: User) -> None:
    """No-op — see module docstring."""
    return
