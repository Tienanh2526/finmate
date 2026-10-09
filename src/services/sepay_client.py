"""Thin wrapper around SePay's own REST API (distinct from the webhook they send
us — this is Finmate calling SePay). Used only by the "link a bank account" flow
(src/api/bank_accounts.py): one SEPAY_API_TOKEN, issued from my.sepay.vn -> API
Access, backs the whole app and lists whatever bank accounts have already been
added to that one SePay merchant account."""

import logging

import httpx

from src.config import get_settings

logger = logging.getLogger(__name__)


class SepayApiError(Exception):
    pass


async def list_sepay_bank_accounts() -> list[dict]:
    """GET /v2/bank-accounts — see developer.sepay.vn/vi/sepay-api/v2/tai-khoan-ngan-hang/danh-sach.
    Raises SepayApiError (message never includes the token) on any failure."""
    settings = get_settings()
    if not settings.sepay_api_token:
        raise SepayApiError("SEPAY_API_TOKEN chưa được cấu hình")

    url = f"{settings.sepay_api_base_url.rstrip('/')}/v2/bank-accounts"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                url,
                headers={"Authorization": f"Bearer {settings.sepay_api_token}"},
                params={"per_page": 100},
            )
    except httpx.HTTPError:
        logger.warning("SePay API call failed (network error)", exc_info=True)
        raise SepayApiError("Không kết nối được tới SePay") from None

    if response.status_code == 401:
        raise SepayApiError("SEPAY_API_TOKEN không hợp lệ hoặc đã hết hạn")
    if response.status_code != 200:
        logger.warning("SePay API returned status=%s", response.status_code)
        raise SepayApiError(f"SePay API trả về lỗi (status={response.status_code})")

    body = response.json()
    return body.get("data", [])
