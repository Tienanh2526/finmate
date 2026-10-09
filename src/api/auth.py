import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db.base import get_db
from src.db.models import AccountStatus, AuthProvider, OtpChallenge, OtpChannel, OtpPurpose, Role, User
from src.models.schemas import (
    AuthUserOut,
    ChangePasswordRequest,
    EmailOtpRequest,
    ForgotPasswordRequest,
    GoogleRegistrationRequest,
    LoginRequest,
    OtpChallengeOut,
    OtpVerifyRequest,
    ResetPasswordRequest,
    UpdateProfileRequest,
)
from src.services.auth import (
    _DUMMY_PASSWORD_HASH,
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from src.services.otp import deliver_otp, generate_otp, hash_otp, mask_destination, verify_otp

router = APIRouter(prefix="/auth")
logger = logging.getLogger(__name__)


def _verify_google_credential(credential: str) -> dict:
    settings = get_settings()
    if not settings.google_client_id:
        raise HTTPException(status_code=503, detail="Google OAuth chưa được cấu hình")
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token

        info = id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            settings.google_client_id,
            # Google issues the token on its own clock. A tiny Windows/NTP drift
            # must not reject an otherwise valid token as "used too early".
            clock_skew_in_seconds=10,
        )
    except Exception as exc:
        # Keep the full cause in the backend terminal.  Previously every failure
        # (expired token, wrong audience, clock skew, or inability to fetch
        # Google's certificates) was hidden behind the same generic message.
        logger.exception("Google ID token verification failed: %s", type(exc).__name__)
        if settings.app_env == "development":
            reason = str(exc).strip() or type(exc).__name__
            raise HTTPException(
                status_code=401,
                detail=f"Google không xác minh được phiên đăng nhập: {reason}",
            ) from exc
        raise HTTPException(status_code=401, detail="Thông tin đăng nhập Google không hợp lệ") from exc
    email = str(info.get("email", "")).lower().strip()
    subject = str(info.get("sub", ""))
    if not email or not subject or not info.get("email_verified"):
        raise HTTPException(status_code=400, detail="Tài khoản Google chưa xác minh email")
    return {**info, "email": email, "sub": subject}


def _challenge_response(challenge: OtpChallenge, code: str) -> OtpChallengeOut:
    settings = get_settings()
    return OtpChallengeOut(
        challenge_id=challenge.id,
        destination_hint=mask_destination(challenge.destination),
        expires_in_seconds=settings.otp_expire_minutes * 60,
        debug_otp=code if settings.app_env != "production" and settings.otp_debug else None,
    )


async def _create_challenge(
    db: AsyncSession,
    channel: OtpChannel,
    destination: str,
    pending_name: str,
    provider_user_id: str | None = None,
    pending_password_hash: str | None = None,
    purpose: OtpPurpose = OtpPurpose.registration,
) -> tuple[OtpChallenge, str]:
    settings = get_settings()
    recent = await db.scalar(
        select(OtpChallenge)
        .where(OtpChallenge.destination == destination, OtpChallenge.consumed_at.is_(None))
        .order_by(OtpChallenge.created_at.desc())
    )
    now = datetime.now(UTC).replace(tzinfo=None)
    if recent and (now - recent.created_at).total_seconds() < settings.otp_resend_seconds:
        raise HTTPException(status_code=429, detail="Vui lòng chờ trước khi yêu cầu mã OTP mới")

    code = generate_otp()
    challenge = OtpChallenge(
        channel=channel,
        purpose=purpose,
        destination=destination,
        code_hash=hash_otp(code),
        pending_name=pending_name,
        pending_password_hash=pending_password_hash,
        provider_user_id=provider_user_id,
        expires_at=now + timedelta(minutes=settings.otp_expire_minutes),
    )
    db.add(challenge)
    await db.commit()
    await db.refresh(challenge)
    await deliver_otp(channel.value, destination, code)
    return challenge, code


def _set_session_cookie(response: Response, user_id: int, role: str) -> None:
    settings = get_settings()
    token = create_access_token(user_id, role)
    # Browsers reject "SameSite=None" without "Secure" outright, so force secure
    # whenever samesite is "none" — independent of app_env (a cross-origin tunnel
    # demo is still "development" but still needs this pairing to work at all).
    secure = settings.app_env == "production" or settings.auth_cookie_samesite == "none"
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        httponly=True,
        samesite=settings.auth_cookie_samesite,
        secure=secure,
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )


@router.post("/login", response_model=AuthUserOut)
async def login(payload: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    email = payload.email.strip().lower()
    user = await db.scalar(select(User).where(User.email == email))
    if user is not None and user.auth_provider == AuthProvider.google:
        raise HTTPException(
            status_code=401,
            detail='Tài khoản này được đăng ký bằng Google. Vui lòng sử dụng nút “Đăng nhập bằng Google”.',
        )
    # Checked before verifying THIS attempt's password — once locked out, even the
    # correct password won't get through; only a password reset clears the counter.
    if user is not None and user.failed_login_attempts >= settings.login_lockout_threshold:
        raise HTTPException(
            status_code=429,
            detail="Bạn đã nhập sai mật khẩu quá nhiều lần. Vui lòng dùng “Quên mật khẩu” để đặt lại mật khẩu.",
        )
    # Always run bcrypt, even when the email doesn't exist — comparing against a fixed
    # dummy hash in that case, instead of short-circuiting on `user is None` — so
    # response time doesn't leak whether the account exists (see _DUMMY_PASSWORD_HASH).
    password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
    password_ok = verify_password(payload.password, password_hash)
    if user is None or not password_ok:
        if user is not None:
            user.failed_login_attempts += 1
            await db.commit()
        raise HTTPException(status_code=401, detail="Email hoặc mật khẩu không đúng")
    if user.status == AccountStatus.locked:
        raise HTTPException(status_code=403, detail="Tài khoản đã bị khóa")

    if user.failed_login_attempts > 0:
        user.failed_login_attempts = 0
        await db.commit()
    _set_session_cookie(response, user.id, user.role.value)
    return user


@router.post("/email/request-otp", response_model=OtpChallengeOut)
async def email_request_otp(payload: EmailOtpRequest, db: AsyncSession = Depends(get_db)):
    email = payload.email.lower().strip()
    if await db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="Email đã được sử dụng")
    challenge, code = await _create_challenge(
        db,
        OtpChannel.email,
        email,
        payload.full_name.strip(),
        pending_password_hash=hash_password(payload.password),
    )
    return _challenge_response(challenge, code)


@router.post("/otp/verify", response_model=AuthUserOut, status_code=201)
async def verify_registration_otp(
    payload: OtpVerifyRequest, response: Response, db: AsyncSession = Depends(get_db)
):
    settings = get_settings()
    challenge = await db.get(OtpChallenge, payload.challenge_id)
    now = datetime.now(UTC).replace(tzinfo=None)
    if challenge is None or challenge.consumed_at is not None:
        raise HTTPException(status_code=400, detail="Yêu cầu OTP không hợp lệ hoặc đã được sử dụng")
    if challenge.purpose != OtpPurpose.registration:
        raise HTTPException(status_code=400, detail="Mã OTP không dùng để đăng ký tài khoản")
    if challenge.expires_at < now:
        raise HTTPException(status_code=400, detail="Mã OTP đã hết hạn")
    if challenge.attempts >= settings.otp_max_attempts:
        raise HTTPException(status_code=429, detail="Bạn đã nhập sai OTP quá số lần cho phép")
    if not verify_otp(payload.code, challenge.code_hash):
        challenge.attempts += 1
        await db.commit()
        raise HTTPException(status_code=400, detail="Mã OTP không đúng")

    if challenge.channel != OtpChannel.email:
        raise HTTPException(status_code=400, detail="Đăng ký bằng số điện thoại không còn được hỗ trợ")
    if challenge.provider_user_id:
        user = User(
            full_name=challenge.pending_name,
            email=challenge.destination,
            password_hash=None,
            auth_provider=AuthProvider.google,
            provider_user_id=challenge.provider_user_id,
            email_verified=True,
            role=Role.user,
        )
    else:
        user = User(
            full_name=challenge.pending_name,
            email=challenge.destination,
            password_hash=challenge.pending_password_hash,
            auth_provider=AuthProvider.password,
            email_verified=True,
            role=Role.user,
        )
    challenge.consumed_at = now
    db.add(user)
    await db.commit()
    await db.refresh(user)
    _set_session_cookie(response, user.id, user.role.value)
    return user


@router.post("/forgot-password/request-otp", response_model=OtpChallengeOut)
async def forgot_password_request_otp(payload: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    email = payload.identifier.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=422, detail="Email không hợp lệ")
    user = await db.scalar(select(User).where(User.email == email))

    if user is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản với email này")
    if user.auth_provider == AuthProvider.google:
        raise HTTPException(
            status_code=400,
            detail='Tài khoản này sử dụng Google. Vui lòng chọn “Đăng nhập bằng Google”.',
        )

    challenge, code = await _create_challenge(
        db,
        OtpChannel.email,
        email,
        user.full_name,
        purpose=OtpPurpose.password_reset,
    )
    return _challenge_response(challenge, code)


@router.post("/google/login", response_model=AuthUserOut)
async def google_login(
    payload: GoogleRegistrationRequest, response: Response, db: AsyncSession = Depends(get_db)
):
    info = _verify_google_credential(payload.credential)
    subject = info["sub"]
    email = info["email"]
    name = str(info.get("name") or email.split("@", 1)[0]).strip()
    picture = str(info.get("picture") or "").strip() or None

    user = await db.scalar(select(User).where(User.provider_user_id == subject))
    if user is not None:
        if user.auth_provider != AuthProvider.google:
            raise HTTPException(status_code=409, detail="Google ID này đã được liên kết với phương thức khác")
        if user.email != email:
            email_owner = await db.scalar(select(User).where(User.email == email))
            if email_owner is not None and email_owner.id != user.id:
                raise HTTPException(status_code=409, detail="Email Google đã được sử dụng bởi tài khoản khác")
            user.email = email
        user.avatar_url = picture
        user.email_verified = True
    else:
        user = await db.scalar(select(User).where(User.email == email))
        if user is not None:
            if user.auth_provider != AuthProvider.google:
                raise HTTPException(
                    status_code=409,
                    detail="Email này đã được đăng ký bằng phương thức khác. Vui lòng đăng nhập bằng phương thức cũ.",
                )
            if user.provider_user_id not in (None, subject):
                raise HTTPException(status_code=409, detail="Email Google đã được liên kết với tài khoản khác")
            user.provider_user_id = subject
            user.avatar_url = picture
            user.email_verified = True
        else:
            user = User(
                full_name=name,
                email=email,
                password_hash=None,
                auth_provider=AuthProvider.google,
                provider_user_id=subject,
                avatar_url=picture,
                email_verified=True,
                role=Role.user,
                status=AccountStatus.active,
            )
            db.add(user)

    try:
        await db.commit()
    except IntegrityError as exc:
        # A unique constraint is the final guard against two concurrent Google
        # callbacks creating the same account.
        await db.rollback()
        user = await db.scalar(
            select(User).where((User.provider_user_id == subject) | (User.email == email))
        )
        if user is None or user.auth_provider != AuthProvider.google or user.provider_user_id != subject:
            raise HTTPException(status_code=409, detail="Tài khoản Google đã được sử dụng") from exc

    if user.status == AccountStatus.locked:
        raise HTTPException(status_code=403, detail="Tài khoản đã bị khóa")
    await db.refresh(user)
    _set_session_cookie(response, user.id, user.role.value)
    return user


@router.post("/forgot-password/reset", status_code=204)
async def reset_forgotten_password(payload: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    challenge = await db.get(OtpChallenge, payload.challenge_id)
    now = datetime.now(UTC).replace(tzinfo=None)
    if challenge is None or challenge.consumed_at is not None:
        raise HTTPException(status_code=400, detail="Yêu cầu OTP không hợp lệ hoặc đã được sử dụng")
    if challenge.purpose != OtpPurpose.password_reset:
        raise HTTPException(status_code=400, detail="Mã OTP không dùng để đặt lại mật khẩu")
    if challenge.expires_at < now:
        raise HTTPException(status_code=400, detail="Mã OTP đã hết hạn")
    if challenge.attempts >= settings.otp_max_attempts:
        raise HTTPException(status_code=429, detail="Bạn đã nhập sai OTP quá số lần cho phép")
    if not verify_otp(payload.code, challenge.code_hash):
        challenge.attempts += 1
        await db.commit()
        raise HTTPException(status_code=400, detail="Mã OTP không đúng")

    if challenge.channel != OtpChannel.email:
        raise HTTPException(status_code=400, detail="Khôi phục mật khẩu bằng số điện thoại không còn được hỗ trợ")
    user = await db.scalar(select(User).where(User.email == challenge.destination))
    if user is None:
        raise HTTPException(status_code=400, detail="Tài khoản không còn tồn tại")

    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    challenge.consumed_at = now
    await db.commit()


@router.post("/logout", status_code=204)
async def logout(response: Response):
    settings = get_settings()
    secure = settings.app_env == "production" or settings.auth_cookie_samesite == "none"
    response.delete_cookie(
        key=settings.auth_cookie_name, path="/", samesite=settings.auth_cookie_samesite, secure=secure
    )


@router.get("/me", response_model=AuthUserOut)
async def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=AuthUserOut)
async def update_profile(
    payload: UpdateProfileRequest, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    if payload.email is not None and payload.email != user.email:
        existing = await db.scalar(select(User).where(User.email == payload.email))
        if existing is not None:
            raise HTTPException(status_code=409, detail="Email đã được sử dụng")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    await db.commit()
    await db.refresh(user)
    return user


@router.post("/change-password", status_code=204)
async def change_password(
    payload: ChangePasswordRequest, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    if user.auth_provider == AuthProvider.google:
        raise HTTPException(
            status_code=400,
            detail="Tài khoản Google không có mật khẩu Finmate. Vui lòng quản lý mật khẩu tại Google.",
        )
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Mật khẩu hiện tại không đúng")
    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    await db.commit()
