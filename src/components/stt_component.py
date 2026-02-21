"""
stt_component.py — Layer 1 (v3 — Deepgram nova-3)
Replaced Cartesia ink-whisper with Deepgram nova-3 for:
  - Better multilingual accuracy (Kannada, Hindi, English)
  - Auto language detection (detect_language=true)
  - Lower transcription latency (~250ms vs ~600ms)
"""
import os

from dotenv import load_dotenv

load_dotenv()

# Deepgram language detection maps to 2-letter ISO codes.
# nova-3 auto-detects and returns the full locale; we simplify to 2-char.
_LANG_MAP = {
    "kn": "kn",
    "kannada": "kn",
    "hi": "hi",
    "hindi": "hi",
    "en": "en",
    "en-us": "en",
    "en-in": "en",
    "en-gb": "en",
}


def _normalize_lang(raw: str) -> str:
    """Normalise Deepgram's verbose language code to a 2-char ISO code."""
    if not raw:
        return "en"
    lower = raw.lower()
    # Direct match first
    if lower in _LANG_MAP:
        return _LANG_MAP[lower]
    # Prefix match (e.g. "kn-IN" → "kn")
    prefix = lower[:2]
    return _LANG_MAP.get(prefix, prefix)


class STTComponent:
    """
    Speech-to-Text using Deepgram nova-3 (REST batch API).

    - Replaces Cartesia ink-whisper
    - Supports Kannada (kn), Hindi (hi), English (en) with auto-detection
    - Returns (transcript_text, language_code) via transcribe_with_lang()
    """

    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv("DEEPGRAM_API_KEY")
        if not self.api_key:
            raise ValueError("DEEPGRAM_API_KEY not set in environment")

        # nova-3 = best multilingual accuracy (successor to nova-2)
        # detect_language=true → Deepgram returns detected lang in response
        # punctuate=true → cleaner transcript
        # filler_words=false → skip "um", "uh" in transcript
        self.url = (
            "https://api.deepgram.com/v1/listen"
            "?model=nova-3"
            "&detect_language=true"
            "&punctuate=true"
            "&filler_words=false"
        )

    async def transcribe(self, audio_bytes: bytes, audio_format: str = "wav") -> dict:
        """
        Transcribe audio bytes using Deepgram nova-3.

        Args:
            audio_bytes: Raw audio content (WAV recommended)
            audio_format: Content-type hint ('wav', 'mp3', etc.)

        Returns:
            dict with keys: text, language, raw
        """
        import httpx

        content_type_map = {
            "wav": "audio/wav",
            "mp3": "audio/mpeg",
            "ogg": "audio/ogg",
            "webm": "audio/webm",
        }
        content_type = content_type_map.get(audio_format.lower(), "audio/wav")

        headers = {
            "Authorization": f"Token {self.api_key}",
            "Content-Type": content_type,
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(self.url, headers=headers, content=audio_bytes)
            response.raise_for_status()
            raw = response.json()

        # Parse Deepgram response structure
        try:
            channel = raw["results"]["channels"][0]
            alternative = channel["alternatives"][0]
            transcript = alternative.get("transcript", "").strip()
            # Deepgram puts detected_language at channel level
            detected = channel.get("detected_language", "en")
        except (KeyError, IndexError):
            transcript = ""
            detected = "en"

        return {
            "text": transcript,
            "language": _normalize_lang(detected),
            "raw": raw,
        }

    async def transcribe_text(self, audio_bytes: bytes, audio_format: str = "wav") -> str:
        """Returns just the transcribed text string."""
        result = await self.transcribe(audio_bytes, audio_format)
        return result.get("text", "")

    async def transcribe_with_lang(self, audio_bytes: bytes, audio_format: str = "wav") -> tuple:
        """
        Returns (text, language_code) tuple.
        language_code is normalized to 2-char ISO: 'en', 'hi', 'kn', etc.
        Falls back to ('', 'en') on empty transcription.
        """
        result = await self.transcribe(audio_bytes, audio_format)
        text = result.get("text", "").strip()
        language = result.get("language", "en") or "en"
        return text, language
