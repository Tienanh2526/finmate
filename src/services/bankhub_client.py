"""Thin async client for SePay Bank Hub (developer.sepay.vn/en/bankhub) — the
self-service counterpart to src/services/sepay_client.py's single-merchant model.
Each FinMate user maps to one Bank Hub "company" (see src/api/bankhub.py); this
module only wraps the HTTP calls, it has no opinion on FinMate's own data model.

Auth is OAuth2 client_credentials: POST /v1/token with Basic(client_id:client_secret)
returns a short-lived Bearer token, cached in-process and refreshed on expiry (with a
30s safety margin so a token doesn't expire mid-request).
"""

import base64
import time

import httpx

from src.config import get_settings

_TOKEN_SAFETY_MARGIN_SECONDS = 30

_cached_token: str | None = None
_cached_token_expires_at: float = 0.0


class BankHubApiError(Exception):
    pass


async def _get_access_token() -> str:
    global _cached_token, _cached_token_expires_at

    if _cached_token is not None and time.monotonic() < _cached_token_expires_at:
        return _cached_token

    settings = get_settings()
    if not settings.sepay_bankhub_client_id or not settings.sepay_bankhub_client_secret:
        raise BankHubApiError("Bank Hub is not configured (missing client_id/client_secret)")

    basic = base64.b64encode(
        f"{settings.sepay_bankhub_client_id}:{settings.sepay_bankhub_client_secret}".encode()
    ).decode()

    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            res = await client.post(
                f"{settings.sepay_bankhub_base_url}/v1/token",
                headers={"Authorization": f"Basic {basic}"},
            )
        except httpx.HTTPError as e:
            raise BankHubApiError(f"Could not reach Bank Hub: {e}") from e

    if res.status_code >= 400:
        raise BankHubApiError(f"Bank Hub token request failed ({res.status_code}): {res.text}")

    body = res.json()
    token = body.get("access_token")
    ttl = body.get("ttl")
    if not token or not isinstance(ttl, (int, float)):
        raise BankHubApiError("Bank Hub token response missing access_token/ttl")

    _cached_token = token
    _cached_token_expires_at = time.monotonic() + ttl - _TOKEN_SAFETY_MARGIN_SECONDS
    return token


async def _request(method: str, path: str, *, json: dict | None = None, params: dict | None = None) -> dict:
    settings = get_settings()
    token = await _get_access_token()

    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            res = await client.request(
                method,
                f"{settings.sepay_bankhub_base_url}{path}",
                headers={"Authorization": f"Bearer {token}"},
                json=json,
                params=params,
            )
        except httpx.HTTPError as e:
            raise BankHubApiError(f"Could not reach Bank Hub: {e}") from e

    if res.status_code >= 400:
        raise BankHubApiError(f"Bank Hub API error ({res.status_code}) on {method} {path}: {res.text}")
    return res.json()


async def create_company(full_name: str) -> str:
    """Returns the new company's xid."""
    body = await _request("POST", "/v1/company/create", json={"full_name": full_name, "status": "Active"})
    xid = body.get("data", {}).get("xid")
    if not xid:
        raise BankHubApiError("Bank Hub create-company response missing data.xid")
    return xid


async def create_link_token(
    company_xid: str, purpose: str = "LINK_BANK_ACCOUNT", completion_redirect_uri: str | None = None
) -> dict:
    """Returns the raw `data` object — callers use `hosted_link_url` and `expires_at`."""
    payload: dict = {"company_xid": company_xid, "purpose": purpose}
    if completion_redirect_uri:
        payload["completion_redirect_uri"] = completion_redirect_uri
    body = await _request("POST", "/v1/link-token/create", json=payload)
    return body.get("data", body)


async def list_company_bank_accounts(company_xid: str) -> list[dict]:
    """All bank accounts linked under this company (across every page)."""
    accounts: list[dict] = []
    page = 1
    while True:
        body = await _request(
            "GET", "/v1/bank-account", params={"company_xid": company_xid, "page": page, "per_page": 50}
        )
        page_accounts = body.get("data", [])
        accounts.extend(page_accounts)
        meta = body.get("meta", {})
        if not meta.get("has_more") or not page_accounts:
            break
        page += 1
    return accounts
