"""
Unit tests for STT Component — Layer 1
Tests Cartesia ink-whisper transcription with a real WAV file.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

import io
import wave

import numpy as np
import pytest

from src.components.stt_component import STTComponent


def make_wav_bytes(duration_ms: int = 2000, sample_rate: int = 16000) -> bytes:
    """Generate a WAV file in memory (440 Hz sine wave)."""
    n_samples = int(sample_rate * duration_ms / 1000)
    t = np.linspace(0, duration_ms / 1000, n_samples, endpoint=False)
    audio = (np.sin(2 * np.pi * 440 * t) * 10000).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio.tobytes())
    return buf.getvalue()


@pytest.mark.asyncio
class TestSTTComponent:
    def test_init_with_env_key(self):
        """Should initialize without raising if CARTESIA_API_KEY is set."""
        stt = STTComponent()
        assert stt.api_key is not None
        assert stt.model == "ink-whisper"

    async def test_transcribe_returns_dict(self):
        """Sending a WAV to Cartesia API should return a dict with 'text' key."""
        stt = STTComponent()
        wav_bytes = make_wav_bytes()
        result = await stt.transcribe(wav_bytes, audio_format="wav")
        assert isinstance(result, dict), f"Expected dict, got: {type(result)}"
        assert "text" in result, f"Response missing 'text' key. Got: {result}"

    async def test_transcribe_text_returns_string(self):
        """transcribe_text() should return a plain string."""
        stt = STTComponent()
        wav_bytes = make_wav_bytes()
        text = await stt.transcribe_text(wav_bytes, audio_format="wav")
        assert isinstance(text, str), f"Expected str, got: {type(text)}"

    async def test_transcribe_accepts_real_wav_if_present(self):
        """If a real test WAV exists, use it instead of synthetic audio."""
        test_file = os.path.join(
            os.path.dirname(__file__), '..', '..', 'data', 'audio_samples', 'test.wav'
        )
        if not os.path.exists(test_file):
            pytest.skip("No real audio sample found at data/audio_samples/test.wav")
        with open(test_file, "rb") as f:
            wav_bytes = f.read()
        stt = STTComponent()
        result = await stt.transcribe(wav_bytes, audio_format="wav")
        print(f"\n  ✓ Transcribed: {result.get('text', '')}")
        assert "text" in result
