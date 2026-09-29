from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import Category


async def resolve_owned_category(db: AsyncSession, category_id: int, user_id: int) -> Category:
    """The shared ownership check for every endpoint that accepts a client-supplied
    category_id — global categories (user_id NULL) or ones owned by this user are
    fine, anything else 404s. Without this, a user could reference another user's
    personal category id directly (an IDOR: the category still exists and satisfies
    the FK, so nothing here rejects it unless explicitly checked), silently attaching
    their own data to it and, via budgets, resolving its private name back to them."""
    category = await db.scalar(
        select(Category).where(
            Category.id == category_id,
            or_(Category.user_id.is_(None), Category.user_id == user_id),
        )
    )
    if category is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy danh mục")
    return category


async def resolve_owned_category_id(db: AsyncSession, category_id: int | None, user_id: int) -> int | None:
    """Same check as resolve_owned_category, but for the common case where the caller
    only needs the validated id back (or None straight through, unchanged)."""
    if category_id is None:
        return None
    category = await resolve_owned_category(db, category_id, user_id)
    return category.id
