"""
Unit tests for TTS Component — Layer 1
Tests Cartesia sonic-2 speech synthesis.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

import pytest

from src.components.tts_component import TTSComponent

OUTPUT_PATH = os.path.join(
    os.path.dirname(__file__), '..', '..', 'data', 'output_tts_test.wav'
)


@pytest.mark.asyncio
class TestTTSComponent:
    def test_init_with_env_key(self):
        """Should initialize without raising if CARTESIA_API_KEY is set."""
        tts = TTSComponent()
        assert tts.api_key is not None
        assert tts.model == "sonic-2"
        assert tts.voice_id is not None

    async def test_synthesize_returns_bytes(self):
        """synthesize() should return non-empty PCM bytes."""
        tts = TTSComponent()
        pcm = await tts.synthesize("Hello, this is a test.")
        assert isinstance(pcm, bytes), f"Expected bytes, got: {type(pcm)}"
        assert len(pcm) > 1000, f"Audio too short: {len(pcm)} bytes"
        print(f"\n  ✓ Got {len(pcm)} bytes of PCM audio")

    async def test_synthesize_to_wav_returns_wav(self):
        """synthesize_to_wav() should return bytes starting with RIFF (WAV header)."""
        tts = TTSComponent()
        wav = await tts.synthesize_to_wav("Testing WAV output.")
        assert wav[:4] == b"RIFF", "Output is not a valid WAV file"

    async def test_synthesize_to_file_creates_wav(self):
        """synthesize_to_file() should write a valid WAV file to disk."""
        tts = TTSComponent()
        os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
        path = await tts.synthesize_to_file(
            "Hello, I'm Mio, your AI assistant. Layer one test passed!",
            OUTPUT_PATH
        )
        assert os.path.exists(path), f"File not created at: {path}"
        size = os.path.getsize(path)
        assert size > 1000, f"WAV file too small: {size} bytes"
        print(f"\n  ✓ Saved TTS audio to: {path} ({size:,} bytes)")
        print(f"  ✓ You can play it to hear the voice quality!")
