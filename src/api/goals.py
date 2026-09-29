from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.base import get_db
from src.db.models import Goal, User
from src.models.schemas import GoalContribution, GoalCreate, GoalOut, GoalUpdate
from src.services.auth import get_current_user
from src.services.goal_feasibility import build_feasibility_warning, check_goal_feasibility
from src.services.notifications import evaluate_goal_notification

router = APIRouter()


async def _get_owned_goal(db: AsyncSession, goal_id: int, user_id: int) -> Goal:
    goal = await db.get(Goal, goal_id)
    if goal is None or goal.user_id != user_id:
        raise HTTPException(status_code=404, detail="Không tìm thấy mục tiêu")
    return goal


@router.get("/goals", response_model=list[GoalOut])
async def list_goals(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(Goal).where(Goal.user_id == user.id).order_by(Goal.created_at))
    return result.scalars().all()


@router.post("/goals", response_model=GoalOut, status_code=201)
async def create_goal(
    payload: GoalCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    goal = Goal(user_id=user.id, **payload.model_dump())
    db.add(goal)
    await db.commit()
    await db.refresh(goal)

    feasibility = await check_goal_feasibility(
        db, user.id, goal.target_amount, goal.saved_amount, goal.deadline, exclude_goal_id=goal.id
    )
    out = GoalOut.model_validate(goal)
    out.feasibility_warning = build_feasibility_warning(feasibility)
    return out


@router.patch("/goals/{goal_id}/contribute", response_model=GoalOut)
async def contribute_to_goal(
    goal_id: int,
    payload: GoalContribution,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    goal = await _get_owned_goal(db, goal_id, user.id)

    goal.saved_amount += payload.amount
    await db.commit()
    await db.refresh(goal)
    await evaluate_goal_notification(db, user.id, goal.id)
    return goal


@router.put("/goals/{goal_id}", response_model=GoalOut)
async def update_goal(
    goal_id: int, payload: GoalUpdate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    goal = await _get_owned_goal(db, goal_id, user.id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(goal, field, value)
    await db.commit()
    await db.refresh(goal)
    return goal


@router.delete("/goals/{goal_id}", status_code=204)
async def delete_goal(
    goal_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    goal = await _get_owned_goal(db, goal_id, user.id)
    await db.delete(goal)
    await db.commit()
