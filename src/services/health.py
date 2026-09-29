import logging
import math
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db.models import AgentLog
from src.services.llm import llm_api_key_configured

logger = logging.getLogger(__name__)


async def check_database(db: AsyncSession) -> bool:
    """Live DB connectivity check — a trivial round-trip query, not a schema check.
    Shared by /health and the admin stats endpoint so both report the same live state
    instead of a hardcoded 'online' string."""
    try:
        await db.execute(text("SELECT 1"))
        return True
    except Exception:
        logger.error("Database health check failed", exc_info=True)
        return False


def latency_percentile(sorted_values: list[int], pct: float) -> int | None:
    """Linear-interpolation percentile over already-sorted values — same method as
    numpy's default, computed by hand to avoid adding a dependency for one function.
    Shared by the admin dashboard and the latency_p95_spike alert so the two can't
    silently disagree from using different percentile math on top of it."""
    if not sorted_values:
        return None
    k = (len(sorted_values) - 1) * pct
    lower, upper = math.floor(k), math.ceil(k)
    if lower == upper:
        return int(sorted_values[int(k)])
    return int(sorted_values[lower] * (upper - k) + sorted_values[upper] * (k - lower))


async def recent_agent_latencies_ms(db: AsyncSession) -> list[int]:
    """Sorted latency_ms values from the last settings.latency_window_minutes — a fixed
    time window, not a fixed call count, so "P95 over the recent window" means the same
    thing regardless of traffic volume (see latency_window_minutes' own docstring in
    config.py for why a count-based window like "last 100 calls" doesn't)."""
    settings = get_settings()
    window_start = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=settings.latency_window_minutes)
    values = (
        await db.scalars(
            select(AgentLog.latency_ms).where(AgentLog.created_at >= window_start, AgentLog.latency_ms.is_not(None))
        )
    ).all()
    return sorted(values)


# In-process cache for the live provider ping below — /health is polled frequently by
# uptime monitors/Railway, and this must never become a live network call (and real
# cost) on every single request. Single-process, in-memory is enough: same pattern as
# alerts.py's _active_alerts de-dupe set, no need for a DB table or distributed cache.
_LLM_LIVE_CHECK_CACHE_SECONDS = 30
_llm_live_check_cache: tuple[float, str] | None = None


async def _live_check_openai_family() -> str:
    """'online'/'offline' from an actual network round-trip — models.list() is the
    standard cheap OpenAI ping (no completion generated, effectively free, fast) and is
    supported by essentially every OpenAI-compatible gateway too."""
    from openai import AsyncOpenAI

    settings = get_settings()
    if settings.llm_provider == "openai_compatible":
        client = AsyncOpenAI(
            api_key=settings.openai_compatible_api_key, base_url=settings.openai_compatible_base_url, timeout=5.0
        )
    else:
        client = AsyncOpenAI(api_key=settings.openai_api_key, timeout=5.0)
    try:
        await client.models.list()
        return "online"
    except Exception:
        logger.warning("LLM provider live health check failed", exc_info=True)
        return "offline"


async def check_llm_status() -> str:
    """'missing_api_key' if no key is configured (no live call attempted); otherwise a
    real, cached-briefly liveness result: 'online' or 'offline' from an actual network
    round-trip to the provider — a missing/invalid key alone can no longer be confused
    with the provider itself being down, and a full outage (provider unreachable,
    timing out, or erroring on every request) now actually surfaces instead of always
    reading 'online' as long as a key string exists. Only the "openai"/"openai_compatible"
    providers get a live check — "google" isn't the provider actually deployed here and
    its SDK's failure modes haven't been verified, so it keeps the old key-only signal
    rather than guessing at an unverified live-check implementation."""
    global _llm_live_check_cache
    settings = get_settings()
    if not llm_api_key_configured():
        return "missing_api_key"
    if settings.llm_provider == "google":
        return "online"

    now = time.monotonic()
    if _llm_live_check_cache is not None and now - _llm_live_check_cache[0] < _LLM_LIVE_CHECK_CACHE_SECONDS:
        return _llm_live_check_cache[1]

    status = await _live_check_openai_family()
    _llm_live_check_cache = (now, status)
    return status
