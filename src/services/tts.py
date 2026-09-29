"""Server-side text-to-speech via OpenAI, replacing the browser's Web Speech API for
voice mode. The client-side `speechSynthesis` engine only sounds right when the user's
OS/browser happens to have a Vietnamese voice installed — many don't, silently falling
back to a foreign-accented default voice, which users found hard to understand and off
brand. Synthesizing server-side guarantees the same voice for every user regardless of
their device.

Fails loud (raises) rather than soft: the caller (src/api/tts.py) has nothing sensible
to substitute for a failed synthesis — unlike a RAG lookup, silence is a worse UX than a
clear error, and the chat text itself is always shown regardless of whether voice
playback succeeds.
"""

import httpx

from src.config import get_settings

OPENAI_TTS_URL = "https://api.openai.com/v1/audio/speech"


async def synthesize_speech(text: str) -> bytes:
    settings = get_settings()
    clean = text.strip()[: settings.tts_max_chars]
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            OPENAI_TTS_URL,
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": settings.tts_model,
                "voice": settings.tts_voice,
                "input": clean,
                "response_format": "mp3",
            },
        )
        response.raise_for_status()
        return response.content
