"""
tts_component.py — Layer 1 (v2 — streaming)
Cartesia sonic-2 TTS with both REST (batch) and WebSocket (streaming) support.
"""
import asyncio
import io
import os
import wave
from typing import AsyncGenerator, Optional

from dotenv import load_dotenv

load_dotenv()


# Cartesia TTS `language` codes supported by sonic-3.
# sonic-3 supports 42 languages including Kannada (kn).
# Any code NOT in this set falls back to 'en'.
CARTESIA_SUPPORTED_LANGUAGES = {
    "en", "hi", "fr", "de", "es", "pt", "zh", "ja", "ko", "nl",
    "it", "pl", "ru", "sv", "tr", "tl", "bg", "ro", "ar", "cs",
    "el", "fi", "hr", "ms", "sk", "da", "ta", "uk", "hu", "no",
    "vi", "bn", "th", "he", "ka", "id", "te", "gu", "kn", "ml",
    "mr", "pa",
}


def _safe_language(lang: str) -> str:
    """Return a Cartesia-safe language code. Unsupported langs fall back to 'en'."""
    return lang if lang in CARTESIA_SUPPORTED_LANGUAGES else "en"


class TTSComponent:
    """
    TTS component using Cartesia sonic-2.
    - synthesize()         → REST API, returns all PCM at once (batch)
    - synthesize_stream()  → WebSocket API, yields PCM chunks as they arrive (streaming)

    NOTE: Kannada (kn) must use language='en' with the Kannada voice ID.
    The voice itself is native Kannada; adding language='kn' causes a 400 error.
    """

    def __init__(self, api_key: str = None, voice_id: str = None):
        self.api_key = api_key or os.getenv("CARTESIA_API_KEY")
        if not self.api_key:
            raise ValueError("CARTESIA_API_KEY not set")

        self.voice_id = voice_id or os.getenv("CARTESIA_VOICE_ID", "a0e99841-438c-4a64-b679-ae501e7d6091")
        self.model = "sonic-3"          # upgraded from sonic-2 — 42 languages incl. kn
        self.cartesia_version = "2025-04-16"

    # ─── REST (batch) — original, kept for pipeline_test.py ──────────────────

    async def synthesize(self, text: str, sample_rate: int = 16000,
                         voice_id: str = None, language: str = "en") -> bytes:
        """
        Synthesize speech from text using REST API (batch).
        Returns all raw PCM bytes at once.
        """
        import httpx

        used_voice = voice_id or self.voice_id
        safe_lang = _safe_language(language)  # kn → en (Kannada voice is self-contained)
        url = "https://api.cartesia.ai/tts/bytes"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Cartesia-Version": self.cartesia_version,
            "Content-Type": "application/json",
        }
        payload = {
            "model_id": self.model,
            "transcript": text,
            "voice": {"mode": "id", "id": used_voice},
            "output_format": {
                "container": "raw",
                "encoding": "pcm_s16le",
                "sample_rate": sample_rate,
            },
            "language": safe_lang,
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            return response.content

    # ─── WebSocket (streaming) — new ─────────────────────────────────────────

    async def synthesize_stream(
        self,
        text: str,
        sample_rate: int = 8000,
        voice_id: str = None,
        language: str = "en",
    ) -> AsyncGenerator[bytes, None]:
        """
        Synthesize speech using Cartesia WebSocket streaming API.
        Yields raw PCM bytes (pcm_s16le) as they are generated.

        First chunk arrives in ~200-400ms vs ~800-1200ms for REST batch.
        """
        from cartesia import AsyncCartesia

        used_voice = voice_id or self.voice_id

        async with AsyncCartesia(api_key=self.api_key) as client:
            # websocket() is async in async client
            ws = await client.tts.websocket()
            try:
                # send() returns an async generator of WebSocketTtsOutput chunks
                safe_lang = _safe_language(language)  # kn → en
                generator = await ws.send(
                    model_id=self.model,
                    transcript=text,
                    voice={"mode": "id", "id": used_voice},
                    output_format={
                        "container": "raw",
                        "encoding": "pcm_s16le",
                        "sample_rate": sample_rate,
                    },
                    language=safe_lang,
                    stream=True,
                )
                async for chunk in generator:
                    if chunk.audio:
                        yield chunk.audio
            finally:
                await ws.close()

    # ─── WAV helpers ──────────────────────────────────────────────────────────

    async def synthesize_to_wav(self, text: str, sample_rate: int = 16000) -> bytes:
        """Synthesize speech and wrap in WAV container."""
        pcm = await self.synthesize(text, sample_rate)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm)
        return buf.getvalue()

    async def synthesize_to_file(self, text: str, output_path: str,
                                 sample_rate: int = 16000) -> str:
        """Synthesize speech and save as WAV file. Returns output_path."""
        wav_bytes = await self.synthesize_to_wav(text, sample_rate)
        with open(output_path, "wb") as f:
            f.write(wav_bytes)
        return output_path


def get_pipecat_tts_service():
    """Returns a configured CartesiaTTSService for use in Pipecat pipelines."""
    from pipecat.services.cartesia import CartesiaTTSService
    return CartesiaTTSService(
        api_key=os.getenv("CARTESIA_API_KEY"),
        voice_id=os.getenv("CARTESIA_VOICE_ID", "a0e99841-438c-4a64-b679-ae501e7d6091"),
        model="sonic-2",
    )
