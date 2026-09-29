import logging
import time

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.base import get_db
from src.db.models import AgentLog, AgentStatus, Category, Transaction, TxSource, TxType, User
from src.models.schemas import OcrConfirmRequest, OcrScanResult, TransactionOut
from src.services.auth import get_current_user
from src.services.categories import resolve_owned_category_id
from src.services.cost import compute_cost_usd
from src.services.llm import classify_llm_error, resolved_llm_model_name
from src.services.notifications import evaluate_budget_notification, evaluate_overall_budget_notification
from src.services.ocr import scan_receipt
from src.services.quota import check_ocr_allowed
from src.services.request_context import request_id_var

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}


@router.post("/transactions/ocr/preview", response_model=OcrScanResult)
async def preview_ocr_scan(
    file: UploadFile, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(status_code=400, detail="Vui lòng tải lên ảnh JPG, PNG hoặc WEBP")
    await check_ocr_allowed(db, user)

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="File rỗng")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File vượt quá giới hạn 10MB")

    categories = list(
        (await db.scalars(select(Category).where(or_(Category.user_id.is_(None), Category.user_id == user.id)))).all()
    )
    model_name = resolved_llm_model_name()
    started = time.perf_counter()
    try:
        result = await scan_receipt(content, file.content_type, categories)
    except Exception as e:
        logger.warning("OCR extraction failed", exc_info=True)
        db.add(
            AgentLog(
                request_id=request_id_var.get(),
                user_id=user.id,
                request_type="ocr",
                model=model_name,
                latency_ms=int((time.perf_counter() - started) * 1000),
                status=AgentStatus.error,
                error_message="OCR extraction failed",
                error_category=classify_llm_error(e),
            )
        )
        await db.commit()
        raise HTTPException(status_code=502, detail="Không thể nhận dạng hóa đơn. Vui lòng thử lại hoặc nhập tay.")

    extraction = result.extraction
    prompt_tokens, completion_tokens = result.prompt_tokens, result.completion_tokens
    db.add(
        AgentLog(
            request_id=request_id_var.get(),
            user_id=user.id,
            request_type="ocr",
            model=model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            tokens=(prompt_tokens or 0) + (completion_tokens or 0) or None,
            cost_usd=compute_cost_usd(model_name, prompt_tokens, completion_tokens),
            latency_ms=int((time.perf_counter() - started) * 1000),
            status=AgentStatus.success,
        )
    )
    await db.commit()

    category = next((c for c in categories if c.id == extraction.category_id), None)
    return OcrScanResult(
        is_receipt=extraction.is_receipt,
        description=extraction.merchant,
        tx_date=result.tx_date,
        amount=extraction.amount,
        type=TxType.chi,
        suggested_category_id=category.id if category else None,
        suggested_category_name=category.name if category else None,
        confidence=extraction.confidence,
    )


@router.post("/transactions/ocr/confirm", response_model=TransactionOut, status_code=201)
async def confirm_ocr_scan(
    payload: OcrConfirmRequest, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    category_id = await resolve_owned_category_id(db, payload.category_id, user.id)
    tx = Transaction(
        user_id=user.id,
        category_id=category_id,
        tx_date=payload.tx_date,
        description=payload.description,
        type=payload.type,
        amount=-abs(payload.amount) if payload.type == TxType.chi else abs(payload.amount),
        note=payload.note,
        source=TxSource.ocr,
    )
    db.add(tx)
    await db.commit()
    await db.refresh(tx)

    if tx.type == TxType.chi:
        period = tx.tx_date.strftime("%Y-%m")
        if tx.category_id is not None:
            await evaluate_budget_notification(db, user.id, tx.category_id, period)
        await evaluate_overall_budget_notification(db, user.id, period)

    return tx
