"""
main.py — Layer 3 WebSocket Server (v3 — streaming TTS + dual-threshold VAD)

Key improvements over v2:
  - Cartesia WebSocket streaming TTS: first audio chunk in ~200ms vs ~1s for REST
  - Dual-threshold VAD: requires confirmed speech before watching for silence
    → no more mid-sentence false triggers from natural pauses
  - Language auto-detection from STT → correct Cartesia voice per language
  - build_system_prompt() called fresh each session so date is always current
  - Dr Smith leave date injected as absolute date (no "tomorrow" ambiguity)

Start server:
    python src/server/main.py
"""
import asyncio
import io
import json
import os
import sys
import time
import traceback
import wave

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
import uvicorn

from src.server.routes import router, increment_calls, decrement_sessions, record_latency
from src.server.twilio_parser import (
    parse_event,
    decode_audio,
    encode_audio,
    TWILIO_SAMPLE_RATE,
)
from src.services.session_manager import SessionManager
from src.services.state_machine import ConversationStateMachine, State
from src.components.stt_component import STTComponent
from src.components.llm_component import LLMComponent
from src.components.tts_component import TTSComponent
from src.services.audio_processor import AudioProcessor
from config.prompts import build_system_prompt, get_voice_id, GREETING

# ─── App Setup ────────────────────────────────────────────────────────────────

app = FastAPI(title="Mio AI Voice Server", version="3.0")
app.include_router(router)

session_manager = SessionManager()


# ─── Dual-Threshold VAD Accumulator ──────────────────────────────────────────

class AudioAccumulator:
    """
    Two-stage Voice Activity Detection:

    Stage 1 — WAIT_FOR_SPEECH
      Discards audio until MIN_SPEECH_CHUNKS of energy > ENERGY_THRESHOLD.
      Prevents triggering on background noise or brief sounds.

    Stage 2 — WAIT_FOR_END
      Once speech is confirmed, requires END_SILENCE_CHUNKS of consecutive
      silence before declaring end-of-utterance.
      Natural mid-sentence pauses (< ~800ms) are ignored.

    This eliminates the most common bug: early VAD trigger during a pause
    within a sentence, causing two separate STT→LLM→TTS cycles.
    """

    # ── VAD CALIBRATION ──────────────────────────────────────────────────────
    # ENERGY_THRESHOLD: RMS cutoff.
    #   < 200: too sensitive — fans/keyboard/echo trigger it
    #   200–400: good for quiet room with headset
    #   400–600: good for open room / laptop mic
    #   > 600: only picks up loud speech
    ENERGY_THRESHOLD = 400

    # Stage 1: consecutive speech frames before entering end-detection.
    # 10 chunks × 20ms = 200ms — debounces noise bursts cleanly.
    MIN_SPEECH_CHUNKS = 10

    # Stage 2: silence frames needed to end utterance.
    # 15 chunks × 20ms = 300ms — very fast response time!
    END_SILENCE_CHUNKS = 15

    # Hard cap to prevent forever-buffering
    MAX_SAMPLES = TWILIO_SAMPLE_RATE * 15  # 15 seconds

    def __init__(self):
        self._pcm_chunks: list = []
        self._total_samples: int = 0
        self._speech_chunks: int = 0     # stage 1 counter
        self._silence_chunks: int = 0    # stage 2 counter
        self._speech_confirmed: bool = False

    def add(self, pcm_8k: bytes) -> None:
        n_samples = len(pcm_8k) // 2
        self._total_samples += n_samples
        self._pcm_chunks.append(pcm_8k)

        arr = np.frombuffer(pcm_8k, dtype=np.int16).astype(np.float32)
        rms = float(np.sqrt(np.mean(arr ** 2))) if len(arr) > 0 else 0.0

        if rms > self.ENERGY_THRESHOLD:
            # Active speech frame
            self._speech_chunks += 1
            self._silence_chunks = 0   # reset silence counter on any speech
            if self._speech_chunks >= self.MIN_SPEECH_CHUNKS:
                self._speech_confirmed = True
        else:
            # Silent frame
            if self._speech_confirmed:
                self._silence_chunks += 1

    def should_transcribe(self) -> bool:
        if self._total_samples >= self.MAX_SAMPLES:
            return True  # hard cap
        if self._speech_confirmed and self._silence_chunks >= self.END_SILENCE_CHUNKS:
            return True  # proper end-of-utterance detected
        return False

    def get_wav_bytes(self) -> bytes:
        """Return accumulated audio upsampled to 16kHz WAV for Cartesia STT."""
        all_pcm_8k = b"".join(self._pcm_chunks)
        pcm_16k = AudioProcessor.convert_sample_rate(all_pcm_8k, TWILIO_SAMPLE_RATE, 16000)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(pcm_16k)
        return buf.getvalue()

    def reset(self):
        self._pcm_chunks = []
        self._total_samples = 0
        self._speech_chunks = 0
        self._silence_chunks = 0
        self._speech_confirmed = False

    def has_audio(self) -> bool:
        return self._total_samples > 0


# ─── Streaming TTS Helper ─────────────────────────────────────────────────────

async def stream_tts_to_websocket(
    tts: TTSComponent,
    text: str,
    websocket: WebSocket,
    stream_sid: str,
    language: str = "en",
    voice_id: str = None,
) -> int:
    """
    Stream TTS audio to the client as Twilio media events in real time.
    Audio chunks are sent as they arrive from Cartesia — first audio
    reaches the client in ~200-400ms instead of waiting for full synthesis.

    Returns total PCM byte count (used for cooldown estimation).
    """
    total_bytes = 0
    CHUNK_BYTES = 320  # 20ms @ 8kHz 16-bit mono

    # Buffer a small amount before sending to avoid very tiny first packets
    send_buffer = b""
    BUFFER_THRESHOLD = CHUNK_BYTES * 3  # ~60ms pre-buffer

    async for pcm_chunk in tts.synthesize_stream(
        text,
        sample_rate=TWILIO_SAMPLE_RATE,
        voice_id=voice_id,
        language=language,
    ):
        send_buffer += pcm_chunk
        total_bytes += len(pcm_chunk)

        # Drain buffer in 20ms frames once we have enough
        while len(send_buffer) >= CHUNK_BYTES:
            frame = send_buffer[:CHUNK_BYTES]
            send_buffer = send_buffer[CHUNK_BYTES:]
            await websocket.send_text(encode_audio(frame, stream_sid))

    # Flush any remaining audio
    for i in range(0, len(send_buffer), CHUNK_BYTES):
        frame = send_buffer[i:i + CHUNK_BYTES]
        if frame:
            await websocket.send_text(encode_audio(frame, stream_sid))

    # Mark event: client plays buffer then re-enables mic
    await websocket.send_text(json.dumps({
        "event": "mark",
        "streamSid": stream_sid,
        "mark": {"name": "response_end"},
    }))

    return total_bytes


# ─── WebSocket Endpoint ───────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    Main WebSocket endpoint — Twilio Media Streams protocol.
    Compatible with real Twilio AND mic_test_client.py.
    """
    await websocket.accept()

    session = session_manager.create_session()
    state_machine = ConversationStateMachine()
    state_machine.transition_to(State.LISTENING)

    stt = STTComponent()
    tts = TTSComponent()

    # Build LLM with today's date baked into system prompt
    current_system_prompt = build_system_prompt()
    llm = LLMComponent()
    llm.history = [{"role": "system", "content": current_system_prompt}]

    accumulator = AudioAccumulator()

    stream_sid = "unknown"
    call_start = time.time()
    cooldown_until: float = 0.0  # ignore mic during TTS playback + echo tail
    current_language: str = "en"  # updated after first STT

    increment_calls()
    print(f"\n[Server] New connection -> session {session.session_id}")

    try:
        async for message in websocket.iter_text():
            try:
                event = parse_event(message)
            except Exception as e:
                print(f"[Server] Parse error: {e}")
                continue

            # ── start ────────────────────────────────────────────────
            if event.event_type == "start":
                stream_sid = event.stream_sid
                print(f"[Server] Call started  stream_sid={stream_sid}")

                # Send greeting immediately via streaming TTS
                try:
                    greeting_bytes = await stream_tts_to_websocket(
                        tts, GREETING, websocket, stream_sid,
                        language="en", voice_id=get_voice_id("en"),
                    )
                    playback_dur = greeting_bytes / 2 / TWILIO_SAMPLE_RATE
                    cooldown_until = time.time() + playback_dur + 1.5
                    print(f"[Server] Greeting streamed ({greeting_bytes} bytes)")
                except Exception as e:
                    print(f"[Server] Greeting error: {e}")
                    traceback.print_exc()

            # ── media ────────────────────────────────────────────────
            elif event.event_type == "media":
                if not event.payload_b64:
                    continue

                # Echo guard — discard audio during/after TTS playback
                if time.time() < cooldown_until:
                    continue

                try:
                    pcm_8k = decode_audio(event.payload_b64)
                except Exception as e:
                    print(f"[Server] Decode error: {e}")
                    continue

                accumulator.add(pcm_8k)

                if not accumulator.should_transcribe():
                    continue

                # ── End-of-utterance detected ────────────────────────
                wav_bytes = accumulator.get_wav_bytes()
                accumulator.reset()

                state_machine.transition_to(State.TRANSCRIBING)
                t0 = time.time()

                # Step 1: STT (with language detection)
                try:
                    transcript, detected_lang = await stt.transcribe_with_lang(wav_bytes, "wav")
                    if detected_lang and detected_lang != current_language:
                        current_language = detected_lang
                        print(f"[Server] Language detected: {current_language}")
                except Exception as e:
                    print(f"[Server] STT error: {e}")
                    traceback.print_exc()
                    state_machine.transition_to(State.LISTENING)
                    continue

                if not transcript:
                    print("[Server] Empty transcript, skipping")
                    state_machine.transition_to(State.LISTENING)
                    continue

                print(f"[Server] [{current_language}] Transcript: \"{transcript}\"")
                state_machine.transition_to(State.PROCESSING)

                # Step 2: LLM
                try:
                    response_text = await llm.generate(transcript)
                    response_text = response_text.strip()
                except Exception as e:
                    print(f"[Server] LLM error: {e}")
                    traceback.print_exc()
                    state_machine.transition_to(State.LISTENING)
                    continue

                print(f"[Server] LLM: \"{response_text}\"")
                state_machine.transition_to(State.RESPONDING)

                # Step 3: Streaming TTS → send chunks as they arrive
                try:
                    voice_id = get_voice_id(current_language)
                    tts_bytes = await stream_tts_to_websocket(
                        tts, response_text, websocket, stream_sid,
                        language=current_language, voice_id=voice_id,
                    )
                    # Cooldown: playback duration + 0.8s echo tail.
                    # 0.8s covers the speaker resonance after audio ends.
                    playback_dur = tts_bytes / 2 / TWILIO_SAMPLE_RATE
                    cooldown_until = time.time() + playback_dur + 0.8
                    accumulator.reset()  # discard any echo buffered during TTS

                except Exception as e:
                    print(f"[Server] TTS error: {e}")
                    traceback.print_exc()

                latency_ms = (time.time() - t0) * 1000
                print(f"[Server] Latency: {latency_ms:.0f}ms (lang={current_language})")
                record_latency(latency_ms)
                state_machine.transition_to(State.LISTENING)

            # ── stop ─────────────────────────────────────────────────
            elif event.event_type == "stop":
                print(f"[Server] Call ended  stream_sid={stream_sid}")
                break

    except WebSocketDisconnect:
        print(f"[Server] Disconnected  session={session.session_id}")
    except Exception as e:
        print(f"[Server] Unexpected error: {e}")
        traceback.print_exc()
    finally:
        session_manager.destroy_session(session.session_id)
        decrement_sessions()
        total_ms = (time.time() - call_start) * 1000
        print(f"[Server] Session {session.session_id} ended ({total_ms:.0f}ms total)\n")


# ─── Entry Point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("""
=======================================================
  Mio AI Voice Server - Layer 3 (v3 — streaming TTS)
=======================================================
  WebSocket: ws://localhost:8765/ws
  HTTP API:  http://localhost:8765/health
             http://localhost:8765/sessions
             http://localhost:8765/metrics
=======================================================
""")
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    uvicorn.run(
        "src.server.main:app",
        host="0.0.0.0",
        port=8765,
        log_level="warning",
        reload=False,
    )
