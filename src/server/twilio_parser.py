"""
twilio_parser.py — Layer 3
Handles Twilio Media Stream protocol encoding/decoding.
Wire format: JSON events over WebSocket, audio in base64-encoded μ-law 8kHz mono.

Twilio media stream event types:
  - "connected"  : initial WebSocket handshake from Twilio
  - "start"      : call started, contains StreamSid and account info
  - "media"      : audio chunk (base64 μ-law 8kHz)
  - "stop"       : call ended

We send back:
  - "media"      : audio response (base64 μ-law 8kHz)
  - "clear"      : ask Twilio to flush its audio buffer (for interruptions)
"""
import base64
import json
from dataclasses import dataclass
from typing import Optional

# Re-use Layer 1's audio processor for μ-law ↔ PCM conversion
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
from src.services.audio_processor import AudioProcessor

# Twilio uses 8kHz μ-law mono
TWILIO_SAMPLE_RATE = 8000
TWILIO_CHANNELS = 1


@dataclass
class TwilioEvent:
    """Parsed Twilio media stream event."""
    event_type: str          # connected | start | media | stop
    stream_sid: str = ""     # unique stream identifier
    call_sid: str = ""       # the Twilio call SID
    payload_b64: str = ""    # raw base64 payload (for media events)
    sequence_number: int = 0


def parse_event(raw: str) -> TwilioEvent:
    """
    Parse a raw WebSocket message string into a TwilioEvent.
    Works for both real Twilio and our mic_test_client.
    """
    data = json.loads(raw)
    event_type = data.get("event", "unknown")

    event = TwilioEvent(event_type=event_type)

    if event_type == "start":
        start = data.get("start", {})
        event.stream_sid = start.get("streamSid", data.get("streamSid", ""))
        event.call_sid = start.get("callSid", "")

    elif event_type == "media":
        media = data.get("media", {})
        event.stream_sid = data.get("streamSid", "")
        event.payload_b64 = media.get("payload", "")
        event.sequence_number = int(media.get("sequenceNumber", 0))

    elif event_type == "stop":
        stop = data.get("stop", {})
        event.stream_sid = data.get("streamSid", "")
        event.call_sid = stop.get("callSid", "")

    elif event_type == "connected":
        pass  # Just a handshake, no useful payload

    return event


def decode_audio(payload_b64: str) -> bytes:
    """
    Decode a Twilio media payload to 16-bit PCM bytes at 8kHz.
    Twilio sends: base64 → μ-law 8kHz → we output: 16-bit PCM 8kHz
    """
    mulaw_bytes = base64.b64decode(payload_b64)
    pcm_bytes = AudioProcessor.mulaw_to_pcm(mulaw_bytes)
    return pcm_bytes


def encode_audio(pcm_bytes: bytes, stream_sid: str) -> str:
    """
    Encode 16-bit PCM bytes into a Twilio media event JSON string.
    PCM 8kHz → μ-law 8kHz → base64 → Twilio media event
    """
    mulaw_bytes = AudioProcessor.pcm_to_mulaw(pcm_bytes)
    payload_b64 = base64.b64encode(mulaw_bytes).decode("utf-8")

    event = {
        "event": "media",
        "streamSid": stream_sid,
        "media": {
            "payload": payload_b64,
        }
    }
    return json.dumps(event)


def build_start_event(stream_sid: str, call_sid: str = "test-call") -> str:
    """Build a Twilio-compatible start event (used by mic_test_client)."""
    return json.dumps({
        "event": "start",
        "streamSid": stream_sid,
        "start": {
            "streamSid": stream_sid,
            "callSid": call_sid,
            "mediaFormat": {
                "encoding": "audio/x-mulaw",
                "sampleRate": TWILIO_SAMPLE_RATE,
                "channels": TWILIO_CHANNELS,
            }
        }
    })


def build_stop_event(stream_sid: str) -> str:
    """Build a Twilio-compatible stop event (used by mic_test_client)."""
    return json.dumps({
        "event": "stop",
        "streamSid": stream_sid,
        "stop": {
            "callSid": "test-call"
        }
    })


def build_clear_event(stream_sid: str) -> str:
    """Tell Twilio to flush its audio buffer (for barge-in/interruptions)."""
    return json.dumps({
        "event": "clear",
        "streamSid": stream_sid,
    })
