from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.base import get_db
from src.db.models import User, UserMemory
from src.models.schemas import UserMemoryOut
from src.services.auth import get_current_user

router = APIRouter()


@router.get("/memories", response_model=list[UserMemoryOut])
async def list_memories(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Everything Finmate AI has remembered about this user — never another user's,
    and never surfaced to admin (see ARCHITECTURE.md Security section)."""
    result = await db.execute(
        select(UserMemory).where(UserMemory.user_id == user.id).order_by(UserMemory.created_at.desc())
    )
    return result.scalars().all()


@router.delete("/memories/{memory_id}", status_code=204)
async def delete_memory(memory_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    memory = await db.get(UserMemory, memory_id)
    if memory is None or memory.user_id != user.id:
        raise HTTPException(status_code=404, detail="Không tìm thấy")
    await db.delete(memory)
    await db.commit()
