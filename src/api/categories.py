from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.base import get_db
from src.db.models import Category, TxType, User
from src.models.schemas import CategoryCreate, CategoryOut
from src.services.auth import get_current_user

router = APIRouter()


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(
    type: TxType | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Global categories (user_id NULL, admin-managed) plus this user's own personal
    ones — never another user's personal categories."""
    stmt = select(Category).where(or_(Category.user_id.is_(None), Category.user_id == user.id))
    if type is not None:
        stmt = stmt.where(Category.type == type)
    result = await db.execute(stmt.order_by(Category.name))
    return result.scalars().all()


@router.post("/categories", response_model=CategoryOut, status_code=201)
async def create_category(
    payload: CategoryCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Creates a personal category (user_id = this user) — never a global one. Global
    categories (user_id NULL) are seeded once via alembic/scripts/seed_db.py; there is
    no admin endpoint to manage them, since admin has no legitimate reason to browse or
    edit categories — including other users' personal ones, which this endpoint never
    exposes."""
    category = Category(**payload.model_dump(), user_id=user.id, is_default=False)
    db.add(category)
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Bạn đã có danh mục với tên và loại này rồi") from e
    await db.refresh(category)
    return category


@router.delete("/categories/{category_id}", status_code=204)
async def delete_category(
    category_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Only the owner can delete their own personal category — global categories
    (user_id NULL) and other users' personal categories are never reachable here."""
    category = await db.get(Category, category_id)
    if category is None or category.user_id != user.id:
        raise HTTPException(status_code=404, detail="Không tìm thấy danh mục")
    await db.delete(category)
    await db.commit()
