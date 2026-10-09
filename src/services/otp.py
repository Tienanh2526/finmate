import asyncio
import hashlib
import hmac
import secrets

from fastapi import HTTPException

from src.config import get_settings
from src.services.email import send_email_sync


def generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(code: str) -> str:
    secret = get_settings().secret_key.encode()
    return hmac.new(secret, code.encode(), hashlib.sha256).hexdigest()


def verify_otp(code: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_otp(code), expected_hash)


def mask_destination(destination: str) -> str:
    if "@" in destination:
        local, domain = destination.split("@", 1)
        return f"{local[:2]}***@{domain}"
    return f"{destination[:4]}***{destination[-3:]}"


def _send_email_sync(destination: str, code: str) -> None:
    settings = get_settings()
    send_email_sync(
        destination,
        "Mã xác minh Finmate",
        f"Mã OTP Finmate của bạn là {code}. Mã có hiệu lực trong {settings.otp_expire_minutes} phút.",
    )


async def deliver_otp(channel: str, destination: str, code: str) -> None:
    settings = get_settings()
    if settings.app_env != "production" and settings.otp_debug:
        return
    try:
        if channel != "email":
            raise RuntimeError("Kênh OTP không được hỗ trợ")
        await asyncio.to_thread(_send_email_sync, destination, code)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Không thể gửi OTP. Vui lòng thử lại sau.") from exc
