"""Receipt OCR via Gemini vision. Extracts merchant, date, amount, and a
best-matching category from an uploaded receipt image. Never writes
anything; the caller (src/api/ocr.py) returns the result for the user to
review/edit, and only a subsequent explicit confirm creates the transaction."""

import base64
import logging
from dataclasses import dataclass
from datetime import date

from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

from src.db.models import Category
from src.services.llm import get_llm

logger = logging.getLogger(__name__)


class ReceiptExtraction(BaseModel):
    is_receipt: bool = Field(
        description="true nếu ảnh này thực sự là hóa đơn/biên lai thanh toán có thể đọc được nội dung; "
        "false nếu ảnh không phải hóa đơn (ảnh khác không liên quan, ảnh mờ/trống không đọc được gì)"
    )
    merchant: str = Field(description="Tên cửa hàng/merchant trên hóa đơn — để trống nếu is_receipt=false")
    # Ngày/tháng/năm tách riêng thành 3 số nguyên thay vì 1 field `date` gộp — live-tested
    # fix for a real bug: asked for one compound date, the model would garble it (e.g. a
    # receipt dated 15/03/2026 came back as "1503-02-26" — day+month digits "15"+"03"
    # landing in the YEAR instead), even though it read the individual digits correctly.
    # Structured output has an easier time with three plain integers than one compound
    # date value; see _build_tx_date below for where these get reassembled and validated.
    tx_day: int | None = Field(default=None, description="Ngày (1-31) của ngày giao dịch trên hóa đơn, một số nguyên")
    tx_month: int | None = Field(default=None, description="Tháng (1-12) của ngày giao dịch trên hóa đơn, một số nguyên")
    tx_year: int | None = Field(
        default=None, description="Năm đầy đủ 4 chữ số (ví dụ 2025, 2026) của ngày giao dịch trên hóa đơn"
    )
    amount: int | None = Field(default=None, description="Tổng số tiền thanh toán trên hóa đơn, đơn vị VND")
    category_id: int | None = Field(default=None, description="category_id phù hợp nhất từ danh sách, hoặc null")
    confidence: float = Field(ge=0.0, le=1.0, description="Độ tin cậy tổng thể của việc trích xuất")


def _build_prompt(categories: list[Category]) -> str:
    cat_lines = "\n".join(f'- id={c.id}, tên="{c.name}"' for c in categories if c.type.value == "chi")
    return (
        "Ảnh này ĐƯỢC NGƯỜI DÙNG KHAI là hóa đơn/biên lai thanh toán, nhưng bạn PHẢI tự xác minh thật "
        "kỹ trước khi tin — đừng mặc định đúng. Đặt is_receipt=true CHỈ KHI ảnh thực sự là hóa đơn/biên "
        "lai/sao kê thanh toán có thể đọc được nội dung; đặt is_receipt=false nếu ảnh là thứ khác (ảnh "
        "chân dung, phong cảnh, ảnh chụp màn hình không liên quan, tài liệu khác...) hoặc quá mờ/thiếu "
        "để xác định là hóa đơn. Khi is_receipt=false, để merchant rỗng và các trường số/ngày là null — "
        "ĐỪNG bịa thông tin cho một ảnh không phải hóa đơn.\n\n"
        "Nếu is_receipt=true, hãy trích xuất thông tin giao dịch từ hóa đơn.\n\n"
        "Danh mục chi tiêu có sẵn (chỉ được chọn category_id từ danh sách này, hoặc null nếu không có "
        "danh mục nào phù hợp rõ ràng):\n"
        f"{cat_lines}\n\n"
        "Trả về tên cửa hàng/merchant, ngày giao dịch, tổng số tiền thanh toán (đơn vị VND, số nguyên "
        "dương), category_id phù hợp nhất, và độ tin cậy tổng thể từ 0 đến 1. Nếu một trường nào đó "
        "không đọc rõ được trên ảnh, để trống (null) thay vì đoán bừa.\n\n"
        "Về riêng ngày giao dịch: hóa đơn Việt Nam thường ghi theo định dạng DD/MM/YYYY (ngày/tháng/năm). "
        "Đọc thật kỹ và điền riêng biệt 3 số tx_day (1-31), tx_month (1-12), tx_year (đúng 4 chữ số, ví dụ "
        "2025 hoặc 2026) — ĐỪNG gộp hay nhầm lẫn chữ số giữa 3 phần này với nhau, và đừng lẫn với giờ in "
        "gần đó trên hóa đơn. Nếu không chắc chắn đọc đúng cả 3 phần, để cả 3 trường là null thay vì đoán bừa."
    )


@dataclass
class ReceiptScanResult:
    extraction: ReceiptExtraction
    # Reassembled from extraction.tx_day/tx_month/tx_year (see _build_tx_date) — None
    # when any of the 3 parts is missing, forms an impossible calendar date (e.g. day=31
    # in April), or is implausible for a receipt (a misread digit can still land on a
    # real calendar date, e.g. year 809 — nothing about a plain `date` catches that).
    tx_date: date | None
    # Token usage off the underlying model call, for cost tracking (src/api/ocr.py logs
    # an AgentLog row from these) — None when the provider doesn't report usage_metadata.
    prompt_tokens: int | None
    completion_tokens: int | None


# No legitimate receipt is dated further back than a few years, or in the future at all.
_MIN_PLAUSIBLE_RECEIPT_YEAR_OFFSET = 5


def _is_plausible_receipt_date(tx_date: date) -> bool:
    today = date.today()
    return today.year - _MIN_PLAUSIBLE_RECEIPT_YEAR_OFFSET <= tx_date.year and tx_date <= today


def _build_tx_date(extraction: ReceiptExtraction) -> date | None:
    if extraction.tx_day is None or extraction.tx_month is None or extraction.tx_year is None:
        return None
    try:
        candidate = date(extraction.tx_year, extraction.tx_month, extraction.tx_day)
    except ValueError:
        logger.warning(
            "OCR returned an impossible day/month/year combo %s/%s/%s — discarding it",
            extraction.tx_day, extraction.tx_month, extraction.tx_year,
        )
        return None
    if not _is_plausible_receipt_date(candidate):
        logger.warning("OCR returned an implausible receipt date %s — discarding it", candidate)
        return None
    return candidate


async def scan_receipt(image_bytes: bytes, mime_type: str, categories: list[Category]) -> ReceiptScanResult:
    b64 = base64.b64encode(image_bytes).decode()
    message = HumanMessage(
        content=[
            {"type": "text", "text": _build_prompt(categories)},
            {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
        ]
    )
    # include_raw=True to also get the raw AIMessage (and its usage_metadata) alongside
    # the parsed extraction — with the default include_raw=False, token usage is thrown
    # away with no way to recover it, which is exactly the cost-tracking gap this fixes.
    structured_llm = get_llm().with_structured_output(ReceiptExtraction, include_raw=True)
    result = await structured_llm.ainvoke([message])
    if result["parsed"] is None:
        raise ValueError(f"OCR structured output parsing failed: {result.get('parsing_error')}")

    extraction = result["parsed"]
    usage = getattr(result["raw"], "usage_metadata", None) or {}
    return ReceiptScanResult(
        extraction=extraction,
        tx_date=_build_tx_date(extraction),
        prompt_tokens=usage.get("input_tokens"),
        completion_tokens=usage.get("output_tokens"),
    )
