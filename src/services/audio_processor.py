"""
Audio Processor — Layer 1 utility
Handles μ-law ↔ PCM conversion, sample rate conversion, and base64 encoding.
Used by the Pipecat transport layer to handle Twilio-format audio.
"""
import base64
import io
import struct
import wave

import numpy as np
from scipy.signal import resample_poly


class AudioProcessor:
    """Utility class for audio format conversions needed in the voice pipeline."""

    # μ-law encode/decode lookup tables
    MU = 255  # μ-law µ constant

    # ------------------------------------------------------------------ #
    #  μ-law / PCM conversion                                             #
    # ------------------------------------------------------------------ #

    @staticmethod
    def pcm_to_mulaw(pcm_bytes: bytes) -> bytes:
        """Convert 16-bit signed PCM bytes to 8-bit μ-law bytes."""
        samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
        # Normalize to [-1, 1]
        normalized = samples / 32768.0
        mu = AudioProcessor.MU
        # Encode
        mulaw = np.sign(normalized) * np.log1p(mu * np.abs(normalized)) / np.log1p(mu)
        # Scale to 0-255 unsigned byte
        mulaw_u8 = ((mulaw + 1) / 2 * mu + 0.5).astype(np.uint8)
        return mulaw_u8.tobytes()

    @staticmethod
    def mulaw_to_pcm(mulaw_bytes: bytes) -> bytes:
        """Convert 8-bit μ-law bytes to 16-bit signed PCM bytes."""
        samples = np.frombuffer(mulaw_bytes, dtype=np.uint8).astype(np.float32)
        mu = AudioProcessor.MU
        # Decode to [-1, 1]
        normalized = (samples / mu) * 2 - 1
        pcm_float = np.sign(normalized) * (1 / mu) * ((1 + mu) ** np.abs(normalized) - 1)
        # Scale back to int16
        pcm_int16 = (pcm_float * 32768.0).clip(-32768, 32767).astype(np.int16)
        return pcm_int16.tobytes()

    # ------------------------------------------------------------------ #
    #  Sample rate conversion                                              #
    # ------------------------------------------------------------------ #

    @staticmethod
    def convert_sample_rate(pcm_bytes: bytes, from_rate: int, to_rate: int) -> bytes:
        """Resample 16-bit signed PCM audio from one sample rate to another."""
        samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
        # Find GCD to keep integers for resample_poly
        from math import gcd
        g = gcd(to_rate, from_rate)
        up = to_rate // g
        down = from_rate // g
        resampled = resample_poly(samples, up, down)
        return resampled.clip(-32768, 32767).astype(np.int16).tobytes()

    @staticmethod
    def upsample_8k_to_16k(pcm_bytes: bytes) -> bytes:
        """Upsample 8 kHz telephony audio to 16 kHz for STT."""
        return AudioProcessor.convert_sample_rate(pcm_bytes, 8000, 16000)

    @staticmethod
    def downsample_16k_to_8k(pcm_bytes: bytes) -> bytes:
        """Downsample 16 kHz audio to 8 kHz for Twilio output."""
        return AudioProcessor.convert_sample_rate(pcm_bytes, 16000, 8000)

    # ------------------------------------------------------------------ #
    #  Base64 encoding (Twilio media payload format)                       #
    # ------------------------------------------------------------------ #

    @staticmethod
    def encode_base64(audio_bytes: bytes) -> str:
        """Encode raw audio bytes to base64 string (Twilio media payload)."""
        return base64.b64encode(audio_bytes).decode("utf-8")

    @staticmethod
    def decode_base64(b64_string: str) -> bytes:
        """Decode base64 audio string from Twilio media event."""
        return base64.b64decode(b64_string)

    # ------------------------------------------------------------------ #
    #  WAV helpers                                                         #
    # ------------------------------------------------------------------ #

    @staticmethod
    def pcm_to_wav(pcm_bytes: bytes, sample_rate: int = 16000, channels: int = 1) -> bytes:
        """Wrap raw PCM bytes in a WAV container."""
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(2)  # 16-bit
            wf.setframerate(sample_rate)
            wf.writeframes(pcm_bytes)
        return buf.getvalue()

    @staticmethod
    def wav_to_pcm(wav_bytes: bytes) -> tuple[bytes, int]:
        """Extract raw PCM bytes and sample rate from a WAV file bytes object."""
        buf = io.BytesIO(wav_bytes)
        with wave.open(buf, "rb") as wf:
            sample_rate = wf.getframerate()
            pcm = wf.readframes(wf.getnframes())
        return pcm, sample_rate
