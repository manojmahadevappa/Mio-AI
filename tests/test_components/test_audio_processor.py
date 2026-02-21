"""
Unit tests for AudioProcessor — Layer 1
Tests μ-law/PCM round-trip, sample rate conversion, and base64 encode/decode.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

import numpy as np
import pytest

from src.services.audio_processor import AudioProcessor


def make_pcm_sine(frequency: int = 440, duration_ms: int = 500, sample_rate: int = 16000) -> bytes:
    """Generate a sine wave as 16-bit PCM bytes for testing."""
    n_samples = int(sample_rate * duration_ms / 1000)
    t = np.linspace(0, duration_ms / 1000, n_samples, endpoint=False)
    wave = (np.sin(2 * np.pi * frequency * t) * 16000).astype(np.int16)
    return wave.tobytes()


class TestMulawConversion:
    def test_pcm_to_mulaw_produces_bytes(self):
        pcm = make_pcm_sine()
        mulaw = AudioProcessor.pcm_to_mulaw(pcm)
        assert isinstance(mulaw, bytes)
        # μ-law is 8-bit so output should be half the byte length of 16-bit PCM
        assert len(mulaw) == len(pcm) // 2

    def test_mulaw_to_pcm_produces_bytes(self):
        pcm = make_pcm_sine()
        mulaw = AudioProcessor.pcm_to_mulaw(pcm)
        recovered = AudioProcessor.mulaw_to_pcm(mulaw)
        assert isinstance(recovered, bytes)

    def test_roundtrip_length_preserved(self):
        pcm = make_pcm_sine()
        mulaw = AudioProcessor.pcm_to_mulaw(pcm)
        recovered = AudioProcessor.mulaw_to_pcm(mulaw)
        # Should recover the same number of samples
        assert len(recovered) == len(pcm)

    def test_roundtrip_signal_approximation(self):
        """After PCM→μ-law→PCM, signal should be close to original (within quantization noise)."""
        pcm = make_pcm_sine()
        mulaw = AudioProcessor.pcm_to_mulaw(pcm)
        recovered = AudioProcessor.mulaw_to_pcm(mulaw)

        orig = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
        recov = np.frombuffer(recovered, dtype=np.int16).astype(np.float32)

        # Max absolute error should be small relative to signal amplitude
        max_error = np.max(np.abs(orig - recov))
        signal_range = np.max(np.abs(orig))
        error_ratio = max_error / (signal_range + 1e-9)
        assert error_ratio < 0.05, f"Round-trip error too high: {error_ratio:.3%}"


class TestSampleRateConversion:
    def test_upsample_8k_to_16k(self):
        pcm_8k = make_pcm_sine(sample_rate=8000)
        pcm_16k = AudioProcessor.upsample_8k_to_16k(pcm_8k)
        # 16kHz should produce ~2x the samples
        samples_8k = len(pcm_8k) // 2
        samples_16k = len(pcm_16k) // 2
        assert abs(samples_16k - samples_8k * 2) <= 2

    def test_downsample_16k_to_8k(self):
        pcm_16k = make_pcm_sine(sample_rate=16000)
        pcm_8k = AudioProcessor.downsample_16k_to_8k(pcm_16k)
        samples_16k = len(pcm_16k) // 2
        samples_8k = len(pcm_8k) // 2
        assert abs(samples_8k - samples_16k // 2) <= 2

    def test_roundtrip_sample_rate(self):
        """Upsampling then downsampling should return approximately original length."""
        pcm_8k = make_pcm_sine(sample_rate=8000, duration_ms=1000)
        pcm_16k = AudioProcessor.upsample_8k_to_16k(pcm_8k)
        pcm_8k_back = AudioProcessor.downsample_16k_to_8k(pcm_16k)
        assert abs(len(pcm_8k_back) - len(pcm_8k)) <= 4


class TestBase64:
    def test_encode_decode_roundtrip(self):
        original = b"hello audio bytes 12345"
        encoded = AudioProcessor.encode_base64(original)
        assert isinstance(encoded, str)
        decoded = AudioProcessor.decode_base64(encoded)
        assert decoded == original

    def test_encode_returns_string(self):
        result = AudioProcessor.encode_base64(b"\x00\x01\x02")
        assert isinstance(result, str)


class TestWavHelpers:
    def test_pcm_to_wav_and_back(self):
        pcm = make_pcm_sine()
        wav = AudioProcessor.pcm_to_wav(pcm, sample_rate=16000)
        recovered_pcm, sample_rate = AudioProcessor.wav_to_pcm(wav)
        assert sample_rate == 16000
        assert recovered_pcm == pcm
