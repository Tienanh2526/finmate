"""Seed the dev database with demo data matching the frontend's mock content.

Usage:
    .venv/Scripts/python scripts/seed_db.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db.base import AsyncSessionLocal, Base, engine  # noqa: E402
from src.services.demo_data import seed_demo_data  # noqa: E402


async def seed() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        result = await seed_demo_data(session)
        if result["already_seeded"]:
            print("Demo data already present — skipping (delete data/app.db to reseed from scratch).")
        else:
            print(
                f"Seeded {result['users']} users, {result['categories']} categories, "
                f"{result['transactions']} transactions, {result['budgets']} budgets, {result['goals']} goals."
            )


if __name__ == "__main__":
    asyncio.run(seed())
