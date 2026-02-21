"""
test_server.py — Layer 3 Integration Tests
Tests for the FastAPI WebSocket server, Twilio parser, and health endpoints.
"""
import asyncio
import base64
import io
import json
import os
import sys
import wave

import numpy as np
import pytest
import pytest_asyncio

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))


def make_wav_bytes(duration_ms: int = 1000, sample_rate: int = 16000) -> bytes:
    """Generate a sine-wave WAV file and return as bytes."""
    n = int(sample_rate * duration_ms / 1000)
    t = np.linspace(0, duration_ms / 1000, n, endpoint=False)
    audio = (np.sin(2 * np.pi * 440 * t) * 8000).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio.tobytes())
    return buf.getvalue()


def make_8k_pcm(duration_ms: int = 500) -> bytes:
    """Generate raw 8kHz PCM bytes."""
    n = int(8000 * duration_ms / 1000)
    t = np.linspace(0, duration_ms / 1000, n, endpoint=False)
    samples = (np.sin(2 * np.pi * 440 * t) * 8000).astype(np.int16)
    return samples.tobytes()


# ─── Twilio Parser Tests ──────────────────────────────────────────────────────

class TestTwilioParser:
    def test_parse_start_event(self):
        from src.server.twilio_parser import parse_event
        raw = json.dumps({
            "event": "start",
            "streamSid": "MX123",
            "start": {"streamSid": "MX123", "callSid": "CA456"}
        })
        event = parse_event(raw)
        assert event.event_type == "start"
        assert event.stream_sid == "MX123"

    def test_parse_media_event(self):
        from src.server.twilio_parser import parse_event
        payload = base64.b64encode(b"\x00" * 160).decode()
        raw = json.dumps({
            "event": "media",
            "streamSid": "MX123",
            "media": {"payload": payload, "sequenceNumber": "1"},
        })
        event = parse_event(raw)
        assert event.event_type == "media"
        assert event.payload_b64 == payload
        assert event.sequence_number == 1

    def test_parse_stop_event(self):
        from src.server.twilio_parser import parse_event
        raw = json.dumps({
            "event": "stop",
            "streamSid": "MX123",
            "stop": {"callSid": "CA456"}
        })
        event = parse_event(raw)
        assert event.event_type == "stop"

    def test_decode_audio_returns_pcm(self):
        from src.server.twilio_parser import decode_audio
        # Create valid μ-law bytes and base64 encode them
        mulaw_bytes = bytes([128] * 160)  # silence in μ-law
        payload_b64 = base64.b64encode(mulaw_bytes).decode()
        pcm = decode_audio(payload_b64)
        assert isinstance(pcm, bytes)
        assert len(pcm) > 0

    def test_encode_audio_returns_twilio_json(self):
        from src.server.twilio_parser import encode_audio
        pcm_8k = make_8k_pcm(20)  # 20ms
        msg = encode_audio(pcm_8k, "MX123")
        data = json.loads(msg)
        assert data["event"] == "media"
        assert data["streamSid"] == "MX123"
        assert "payload" in data["media"]

    def test_mulaw_roundtrip(self):
        from src.server.twilio_parser import decode_audio, encode_audio
        pcm_original = make_8k_pcm(20)
        # Encode to Twilio
        media_json = encode_audio(pcm_original, "MX123")
        payload_b64 = json.loads(media_json)["media"]["payload"]
        # Decode back
        pcm_decoded = decode_audio(payload_b64)
        # Should be approximately similar length
        assert abs(len(pcm_decoded) - len(pcm_original)) <= 4

    def test_build_start_event(self):
        from src.server.twilio_parser import build_start_event
        msg = build_start_event("MX123")
        data = json.loads(msg)
        assert data["event"] == "start"
        assert data["streamSid"] == "MX123"

    def test_build_stop_event(self):
        from src.server.twilio_parser import build_stop_event
        msg = build_stop_event("MX123")
        data = json.loads(msg)
        assert data["event"] == "stop"


# ─── Routes / Health Tests ────────────────────────────────────────────────────

class TestRoutes:
    def test_health_endpoint(self):
        from fastapi.testclient import TestClient
        from src.server.main import app
        client = TestClient(app)
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "uptime_seconds" in data

    def test_sessions_endpoint(self):
        from fastapi.testclient import TestClient
        from src.server.main import app
        client = TestClient(app)
        response = client.get("/sessions")
        assert response.status_code == 200
        data = response.json()
        assert "active_sessions" in data
        assert "total_calls" in data

    def test_metrics_endpoint(self):
        from fastapi.testclient import TestClient
        from src.server.main import app
        client = TestClient(app)
        response = client.get("/metrics")
        assert response.status_code == 200
        data = response.json()
        assert "avg_latency_ms" in data
        assert "completed_calls" in data


# ─── WebSocket Connection Test ────────────────────────────────────────────────

class TestWebSocket:
    def test_websocket_accepts_connection(self):
        from fastapi.testclient import TestClient
        from src.server.main import app
        client = TestClient(app)
        with client.websocket_connect("/ws") as ws:
            # Send a start event
            ws.send_text(json.dumps({
                "event": "start",
                "streamSid": "MX_TEST",
                "start": {
                    "streamSid": "MX_TEST",
                    "callSid": "CA_TEST",
                    "mediaFormat": {
                        "encoding": "audio/x-mulaw",
                        "sampleRate": 8000,
                        "channels": 1,
                    }
                }
            }))
            # Send a stop event to cleanly close
            ws.send_text(json.dumps({
                "event": "stop",
                "streamSid": "MX_TEST",
                "stop": {"callSid": "CA_TEST"}
            }))
        # If we got here without exception, WebSocket accepted the connection

    def test_websocket_handles_silence_without_crash(self):
        """Send silent audio frames — server should quietly ignore (below VAD threshold)."""
        from fastapi.testclient import TestClient
        from src.server.main import app
        client = TestClient(app)

        silence_mulaw = bytes([255] * 160)  # silence in μ-law
        payload_b64 = base64.b64encode(silence_mulaw).decode()

        with client.websocket_connect("/ws") as ws:
            ws.send_text(json.dumps({
                "event": "start", "streamSid": "MX_SIL",
                "start": {"streamSid": "MX_SIL", "callSid": "CA_SIL",
                          "mediaFormat": {"encoding": "audio/x-mulaw",
                                          "sampleRate": 8000, "channels": 1}}
            }))
            # Send some silent frames
            for _ in range(10):
                ws.send_text(json.dumps({
                    "event": "media",
                    "streamSid": "MX_SIL",
                    "media": {"payload": payload_b64, "sequenceNumber": "1"},
                }))
            ws.send_text(json.dumps({
                "event": "stop", "streamSid": "MX_SIL",
                "stop": {"callSid": "CA_SIL"}
            }))
