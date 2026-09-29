import smtplib
from email.message import EmailMessage

import httpx

from src.config import get_settings

RESEND_API_URL = "https://api.resend.com/emails"


def send_email_sync(destination: str, subject: str, body: str) -> None:
    """Blocking send — call via asyncio.to_thread from async code. Raises if email
    isn't configured or the send fails; callers decide how to handle that. Shared by
    OTP delivery (src/services/otp.py) and ops alerting (src/services/alerts.py) so
    there's one place that knows how to talk to the configured provider.

    Two providers because raw SMTP (25/465/587) is blocked outbound on some hosts
    (e.g. Railway, for abuse prevention) — smtplib fails there with "Network is
    unreachable" no matter how SMTP_HOST/PORT are set. Resend talks plain HTTPS, which
    isn't blocked the same way."""
    settings = get_settings()
    if settings.email_provider == "resend":
        _send_via_resend(destination, subject, body)
    else:
        _send_via_smtp(destination, subject, body)


def _send_via_resend(destination: str, subject: str, body: str) -> None:
    settings = get_settings()
    if not settings.resend_api_key or not settings.resend_from_email:
        raise RuntimeError("Resend chưa được cấu hình")
    response = httpx.post(
        RESEND_API_URL,
        headers={"Authorization": f"Bearer {settings.resend_api_key}"},
        json={
            "from": settings.resend_from_email,
            "to": [destination],
            "subject": subject,
            "text": body,
        },
        timeout=15,
    )
    response.raise_for_status()


def _send_via_smtp(destination: str, subject: str, body: str) -> None:
    settings = get_settings()
    if not settings.smtp_host or not settings.smtp_from_email:
        raise RuntimeError("SMTP chưa được cấu hình")
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from_email
    message["To"] = destination
    message.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)
