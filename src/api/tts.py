import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db.base import get_db
from src.db.models import AgentLog, AgentStatus, User
from src.models.schemas import TtsRequest
from src.services.auth import get_current_user
from src.services.quota import check_voice_quota
from src.services.tts import synthesize_speech

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/tts")
async def text_to_speech(
    payload: TtsRequest, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    settings = get_settings()
    if not settings.tts_enabled or not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="Tính năng đọc giọng nói hiện chưa khả dụng.")
    await check_voice_quota(db, user, payload.text)

    try:
        audio = await synthesize_speech(payload.text)
    except httpx.HTTPStatusError:
        logger.warning("TTS synthesis failed for user_id=%s", user.id, exc_info=True)
        raise HTTPException(status_code=502, detail="Không thể tạo giọng đọc. Vui lòng thử lại.") from None

    # cost_usd left unknown — OpenAI's speech endpoint returns raw audio bytes, no usage/
    # token counts to compute an exact figure from (see src/services/cost.py's principle:
    # never estimate a $ figure that wasn't actually reported by the provider).
    db.add(
        AgentLog(
            user_id=user.id,
            request_type="tts",
            model=settings.tts_model,
            tokens=len(payload.text),
            status=AgentStatus.success,
        )
    )
    await db.commit()

    return Response(content=audio, media_type="audio/mpeg")
