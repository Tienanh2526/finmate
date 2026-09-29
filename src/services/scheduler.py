"""In-process background loop for calendar-triggered checks — no external scheduler
(no Celery/cron/APScheduler dependency). Runs once at app startup and then on a fixed
interval for as long as the app process is alive; see src/main.py's lifespan for
where this task is started/cancelled.
"""

import asyncio
import logging

from sqlalchemy import select

from src.db.base import AsyncSessionLocal
from src.db.models import AccountStatus, User
from src.services.spending_pattern import (
    check_and_notify_payday_spike,
    check_and_notify_purchase_streak,
    check_and_notify_spending_pattern,
)

logger = logging.getLogger(__name__)


async def run_spending_pattern_check_all_users() -> None:
    """One pass over every active user. Each user gets their own short-lived session
    (matching the pattern the agent tools use) so one user's failure can't roll back
    or block another's."""
    async with AsyncSessionLocal() as session:
        user_ids = (await session.scalars(select(User.id).where(User.status == AccountStatus.active))).all()

    for user_id in user_ids:
        async with AsyncSessionLocal() as session:
            try:
                await check_and_notify_spending_pattern(session, user_id)
            except Exception:
                logger.warning("Spending pattern check failed for user %s", user_id, exc_info=True)
        async with AsyncSessionLocal() as session:
            try:
                await check_and_notify_payday_spike(session, user_id)
            except Exception:
                logger.warning("Payday spike check failed for user %s", user_id, exc_info=True)
        async with AsyncSessionLocal() as session:
            try:
                await check_and_notify_purchase_streak(session, user_id)
            except Exception:
                logger.warning("Purchase streak check failed for user %s", user_id, exc_info=True)


async def spending_pattern_scheduler_loop(interval_seconds: int) -> None:
    """Runs forever until cancelled. Checks immediately on startup (so a short-lived
    dev restart still gets one pass), then every `interval_seconds`. The underlying
    check is idempotent per user per month, so re-running within the same day/window
    on every tick is harmless — no separate "already ran today" state to track."""
    while True:
        try:
            await run_spending_pattern_check_all_users()
        except Exception:
            logger.warning("Spending pattern scheduler tick failed", exc_info=True)
        await asyncio.sleep(interval_seconds)
