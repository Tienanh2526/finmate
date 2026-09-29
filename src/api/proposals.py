import json
import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.base import get_db
from src.db.models import (
    ActionSource,
    ApprovalStatus,
    AuditLog,
    Budget,
    Category,
    ClassificationStatus,
    Goal,
    OverallBudget,
    Transaction,
    TxSource,
    TxType,
    User,
)
from src.models.schemas import ProposalOut
from src.services.auth import get_current_user
from src.services.notifications import evaluate_budget_notification, evaluate_overall_budget_notification
from src.services.wallet import get_or_create_cash_account

router = APIRouter()
logger = logging.getLogger(__name__)


def _check_owner(proposal: AuditLog, user: User) -> None:
    # No admin bypass, deliberately — a HITL proposal is the user's own pending
    # financial decision; admin approving/rejecting it on their behalf (or even just
    # viewing its contents) has no legitimate use case and was never a considered
    # feature, just an unexamined default.
    if proposal.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not your proposal")


async def _get_pending_proposal(db: AsyncSession, proposal_id: int, user: User) -> AuditLog:
    proposal = await db.get(AuditLog, proposal_id)
    if proposal is None or proposal.source != ActionSource.ai_agent or proposal.action_payload is None:
        raise HTTPException(status_code=404, detail="Proposal not found")
    _check_owner(proposal, user)
    if proposal.approval != ApprovalStatus.pending:
        raise HTTPException(status_code=409, detail=f"Proposal already {proposal.approval}")
    return proposal


async def _to_proposal_out(db: AsyncSession, proposal: AuditLog) -> ProposalOut:
    category_name = None
    if proposal.action_payload:
        payload = json.loads(proposal.action_payload)
        category_id = payload.get("category_id")
        category = await db.get(Category, category_id) if category_id is not None else None
        category_name = category.name if category else None

    return ProposalOut(
        id=proposal.id,
        user_id=proposal.user_id,
        action=proposal.action,
        old_value=proposal.old_value,
        new_value=proposal.new_value,
        category_name=category_name,
        approval=proposal.approval,
        result=proposal.result,
        created_at=proposal.created_at,
        result_transaction_id=proposal.result_transaction_id,
    )


@router.get("/proposals/{proposal_id}", response_model=ProposalOut)
async def get_proposal(
    proposal_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    proposal = await db.get(AuditLog, proposal_id)
    if proposal is None or proposal.source != ActionSource.ai_agent or proposal.action_payload is None:
        raise HTTPException(status_code=404, detail="Proposal not found")
    _check_owner(proposal, user)
    return await _to_proposal_out(db, proposal)


@router.post("/proposals/{proposal_id}/approve", response_model=ProposalOut)
async def approve_proposal(
    proposal_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    proposal = await _get_pending_proposal(db, proposal_id, user)
    payload = json.loads(proposal.action_payload)

    if payload["type"] == "update_budget":
        # Look up (or create) the target budget row and apply the proposed limit.
        existing = await db.scalar(
            select(Budget).where(
                Budget.user_id == proposal.user_id,
                Budget.category_id == payload["category_id"],
                Budget.period == payload["period"],
            )
        )
        if existing is not None:
            existing.limit_amount = payload["new_limit_amount"]
        else:
            db.add(
                Budget(
                    user_id=proposal.user_id,
                    category_id=payload["category_id"],
                    period=payload["period"],
                    limit_amount=payload["new_limit_amount"],
                )
            )
    elif payload["type"] == "update_overall_budget":
        existing = await db.scalar(
            select(OverallBudget).where(
                OverallBudget.user_id == proposal.user_id, OverallBudget.period == payload["period"]
            )
        )
        if existing is not None:
            existing.limit_amount = payload["new_limit_amount"]
        else:
            db.add(
                OverallBudget(
                    user_id=proposal.user_id, period=payload["period"], limit_amount=payload["new_limit_amount"]
                )
            )
    elif payload["type"] == "create_goal":
        db.add(
            Goal(
                user_id=proposal.user_id,
                name=payload["name"],
                icon=payload.get("icon") or "🎯",
                target_amount=payload["target_amount"],
                deadline=date.fromisoformat(payload["deadline"]) if payload.get("deadline") else None,
            )
        )
    elif payload["type"] == "create_transaction":
        cash_account_id = None
        if payload.get("is_cash"):
            cash_account = await get_or_create_cash_account(db, proposal.user_id)
            cash_account_id = cash_account.id
        transaction = Transaction(
            user_id=proposal.user_id,
            category_id=payload["category_id"],
            cash_account_id=cash_account_id,
            tx_date=date.fromisoformat(payload["tx_date"]),
            description=payload["description"],
            type=TxType(payload["tx_type"]),
            amount=payload["amount"],
            note=payload.get("note"),
            source=TxSource.ai_agent,
            classification_confidence=payload.get("classification_confidence"),
            classification_status=(
                ClassificationStatus(payload["classification_status"]) if payload.get("classification_status") else None
            ),
            merchant=payload.get("merchant"),
        )
        db.add(transaction)
        # Flushed (not just added) so transaction.id is populated before the proposal
        # row below records it — the chat UI's "Xem giao dịch" link needs the real id.
        await db.flush()
        proposal.result_transaction_id = transaction.id
    elif payload["type"] == "create_category":
        # Matched in Python, not SQL: SQLite's LOWER()/LIKE are ASCII-only and mangle
        # Vietnamese diacritics — same reasoning as every other category lookup in
        # this codebase (see src/agents/tools/action_tools.py).
        same_scope = (
            await db.scalars(
                select(Category).where(
                    Category.type == TxType(payload["tx_type"]),
                    or_(Category.user_id.is_(None), Category.user_id == proposal.user_id),
                )
            )
        ).all()
        if any(c.name.lower() == payload["name"].lower() for c in same_scope):
            raise HTTPException(status_code=409, detail=f"Danh mục '{payload['name']}' đã tồn tại")
        db.add(
            Category(
                user_id=proposal.user_id,
                name=payload["name"],
                icon=payload.get("icon") or "📦",
                type=TxType(payload["tx_type"]),
                is_default=False,
            )
        )
    else:
        raise HTTPException(status_code=400, detail=f"Unknown proposal type: {payload['type']}")

    proposal.approval = ApprovalStatus.approved
    proposal.result = "success"
    await db.commit()
    await db.refresh(proposal)

    if payload["type"] == "create_transaction" and payload["tx_type"] == "chi":
        # The transaction itself is already committed above — a failure here is a
        # secondary side effect (a budget-threshold notification), not the business
        # action the user actually approved. Must not turn into a 500 that implies the
        # whole approval failed when it didn't: that would both mislead the user (their
        # transaction WAS created) and risk a duplicate if they retry the "failed"
        # approval. Logged for admin visibility instead of silently swallowed.
        period = date.fromisoformat(payload["tx_date"]).strftime("%Y-%m")
        try:
            if payload["category_id"] is not None:
                await evaluate_budget_notification(db, proposal.user_id, payload["category_id"], period)
            await evaluate_overall_budget_notification(db, proposal.user_id, period)
        except Exception:
            logger.error(
                "Budget notification evaluation failed after proposal #%s was approved successfully",
                proposal.id,
                exc_info=True,
            )

    return await _to_proposal_out(db, proposal)


@router.post("/proposals/{proposal_id}/reject", response_model=ProposalOut)
async def reject_proposal(
    proposal_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    proposal = await _get_pending_proposal(db, proposal_id, user)
    proposal.approval = ApprovalStatus.rejected
    proposal.result = "cancelled"
    await db.commit()
    await db.refresh(proposal)
    return await _to_proposal_out(db, proposal)
