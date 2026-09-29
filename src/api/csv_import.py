from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.base import get_db
from src.db.models import Category, Transaction, TxSource, TxType, User
from src.models.schemas import CsvImportConfirmRequest, CsvImportPreview, CsvImportResult
from src.services.auth import get_current_user
from src.services.categories import resolve_owned_category_id
from src.services.categorization import suggest_categories
from src.services.csv_import import parse_csv_preview
from src.services.notifications import evaluate_budget_notification, evaluate_overall_budget_notification
from src.services.recurring import detect_and_upsert_recurring_transactions

router = APIRouter()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # matches the 10MB limit shown on the Import CSV page


@router.post("/transactions/import-csv/preview", response_model=CsvImportPreview)
async def preview_csv_import(
    file: UploadFile,
    auto_categorize: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not file.filename or not file.filename.lower().endswith((".csv", ".xlsx", ".xls", ".txt")):
        raise HTTPException(status_code=400, detail="Vui lòng tải lên file .csv, .xlsx hoặc .txt")

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File vượt quá giới hạn 10MB")

    rows = await parse_csv_preview(db, content, user.id, file.filename)

    if auto_categorize:
        categories = (
            await db.scalars(select(Category).where(or_(Category.user_id.is_(None), Category.user_id == user.id)))
        ).all()
        suggestions = await suggest_categories(rows, categories)
        for row in rows:
            if row.row_number in suggestions:
                suggestion = suggestions[row.row_number]
                row.suggested_category_id = suggestion.category_id
                row.suggestion_confidence = suggestion.confidence
                row.suggested_merchant = suggestion.merchant

    valid_count = sum(1 for r in rows if r.valid)
    return CsvImportPreview(total=len(rows), valid_count=valid_count, invalid_count=len(rows) - valid_count, rows=rows)


@router.post("/transactions/import-csv/confirm", response_model=CsvImportResult, status_code=201)
async def confirm_csv_import(
    payload: CsvImportConfirmRequest, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    touched_budgets: set[tuple[int, str]] = set()
    touched_periods: set[str] = set()
    for row in payload.rows:
        category_id = await resolve_owned_category_id(db, row.category_id, user.id)
        signed_amount = -abs(row.amount) if row.type == TxType.chi else abs(row.amount)
        db.add(
            Transaction(
                user_id=user.id,
                category_id=category_id,
                tx_date=row.tx_date,
                tx_time=row.tx_time,
                description=row.description,
                type=row.type,
                amount=signed_amount,
                note=row.note,
                source=TxSource.csv_import,
                merchant=row.merchant,
            )
        )
        if row.type == TxType.chi:
            touched_periods.add(row.tx_date.strftime("%Y-%m"))
            if category_id is not None:
                touched_budgets.add((category_id, row.tx_date.strftime("%Y-%m")))
    await db.commit()

    for category_id, period in touched_budgets:
        await evaluate_budget_notification(db, user.id, category_id, period)
    for period in touched_periods:
        await evaluate_overall_budget_notification(db, user.id, period)

    # Detected against the user's full history (not just this import's rows), so a
    # pattern spanning this import and earlier manually-entered transactions still
    # gets caught. Never creates real transactions — only pending proposals.
    newly_detected = await detect_and_upsert_recurring_transactions(db, user.id)
    await db.commit()

    return CsvImportResult(imported=len(payload.rows), recurring_detected=len(newly_detected))
