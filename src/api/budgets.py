from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.base import get_db
from src.db.models import Budget, Category, OverallBudget, User
from src.models.schemas import BudgetCreate, BudgetOut, BudgetUpdate, OverallBudgetCreate, OverallBudgetOut
from src.services.analytics import category_spent_range, income_expense_totals
from src.services.auth import get_current_user
from src.services.categories import resolve_owned_category
from src.services.period import period_bounds

router = APIRouter()


async def _get_owned_budget(db: AsyncSession, budget_id: int, user_id: int) -> Budget:
    budget = await db.get(Budget, budget_id)
    if budget is None or budget.user_id != user_id:
        raise HTTPException(status_code=404, detail="Không tìm thấy ngân sách")
    return budget


async def _budget_out(db: AsyncSession, budget: Budget) -> BudgetOut:
    start, end = period_bounds(budget.period)
    category_name = await db.scalar(select(Category.name).where(Category.id == budget.category_id))
    spent = await category_spent_range(db, budget.user_id, budget.category_id, start, end)
    return BudgetOut(
        id=budget.id, user_id=budget.user_id, category_id=budget.category_id,
        category_name=category_name or "Khác", period=budget.period,
        limit_amount=budget.limit_amount, spent=spent or 0,
    )


@router.get("/budgets", response_model=list[BudgetOut])
async def list_budgets(period: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    start, end = period_bounds(period)

    result = await db.execute(
        select(Budget, Category.name)
        .join(Category, Budget.category_id == Category.id)
        .where(Budget.user_id == user.id, Budget.period == period)
    )
    rows = result.all()

    out = []
    for budget, category_name in rows:
        spent = await category_spent_range(db, user.id, budget.category_id, start, end)
        out.append(
            BudgetOut(
                id=budget.id,
                user_id=budget.user_id,
                category_id=budget.category_id,
                category_name=category_name,
                period=budget.period,
                limit_amount=budget.limit_amount,
                spent=spent,
            )
        )
    return out


@router.post("/budgets", response_model=BudgetOut, status_code=201)
async def create_budget(
    payload: BudgetCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    category = await resolve_owned_category(db, payload.category_id, user.id)

    budget = Budget(user_id=user.id, **payload.model_dump())
    db.add(budget)
    await db.commit()
    await db.refresh(budget)

    return BudgetOut(
        id=budget.id,
        user_id=budget.user_id,
        category_id=budget.category_id,
        category_name=category.name,
        period=budget.period,
        limit_amount=budget.limit_amount,
        spent=0,
    )


async def _overall_budget_out(db: AsyncSession, overall: OverallBudget) -> OverallBudgetOut:
    _income, expense = await income_expense_totals(db, overall.user_id, overall.period)
    return OverallBudgetOut(
        id=overall.id, user_id=overall.user_id, period=overall.period,
        limit_amount=overall.limit_amount, spent=expense,
    )


# NOTE: these /budgets/overall routes must stay registered before the dynamic
# /budgets/{budget_id} routes below — otherwise FastAPI matches "overall" against
# {budget_id}: int first and 422s instead of falling through to these handlers.
@router.get("/budgets/overall", response_model=OverallBudgetOut | None)
async def get_overall_budget(period: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    overall = await db.scalar(select(OverallBudget).where(OverallBudget.user_id == user.id, OverallBudget.period == period))
    if overall is None:
        return None
    return await _overall_budget_out(db, overall)


@router.put("/budgets/overall", response_model=OverallBudgetOut)
async def upsert_overall_budget(
    payload: OverallBudgetCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    overall = await db.scalar(
        select(OverallBudget).where(OverallBudget.user_id == user.id, OverallBudget.period == payload.period)
    )
    if overall is None:
        overall = OverallBudget(user_id=user.id, period=payload.period, limit_amount=payload.limit_amount)
        db.add(overall)
    else:
        overall.limit_amount = payload.limit_amount
    await db.commit()
    await db.refresh(overall)
    return await _overall_budget_out(db, overall)


@router.delete("/budgets/overall/{overall_budget_id}", status_code=204)
async def delete_overall_budget(
    overall_budget_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    overall = await db.get(OverallBudget, overall_budget_id)
    if overall is None or overall.user_id != user.id:
        raise HTTPException(status_code=404, detail="Không tìm thấy ngân sách tổng")
    await db.delete(overall)
    await db.commit()


@router.put("/budgets/{budget_id}", response_model=BudgetOut)
async def update_budget(
    budget_id: int, payload: BudgetUpdate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    budget = await _get_owned_budget(db, budget_id, user.id)
    budget.limit_amount = payload.limit_amount
    await db.commit()
    await db.refresh(budget)
    return await _budget_out(db, budget)


@router.delete("/budgets/{budget_id}", status_code=204)
async def delete_budget(
    budget_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    budget = await _get_owned_budget(db, budget_id, user.id)
    await db.delete(budget)
    await db.commit()
