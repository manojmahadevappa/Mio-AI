"""
mic_test_client.py — Layer 3 (v2 — echo fixed)
Live microphone test client using full Twilio media stream format.

KEY FIX: mic is MUTED during TTS playback to prevent acoustic echo feedback.
The two tasks (capture and playback) coordinate via a shared `playback_active` flag.

Usage:
    python src/server/main.py        # Terminal 1
    python tools/mic_test_client.py  # Terminal 2 — then speak!
Press Ctrl+C to end.
"""
import asyncio
import base64
import json
import os
import sys
import time
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv()

SERVER_URL = "ws://localhost:8765/ws"
SAMPLE_RATE = 8000
CHANNELS = 1
CHUNK_MS = 20
CHUNK_FRAMES = int(SAMPLE_RATE * CHUNK_MS / 1000)   # 160 samples = 320 bytes
# Extra silence to discard after playback ends (prevents echo tail)
ECHO_TAIL_CHUNKS = 25   # ~500ms


# ─── μ-law helpers ────────────────────────────────────────────────────────────

def _pcm_to_mulaw(pcm_bytes: bytes) -> bytes:
    import numpy as np
    samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
    normalized = samples / 32768.0
    mu = 255.0
    mulaw = np.sign(normalized) * np.log1p(mu * np.abs(normalized)) / np.log1p(mu)
    mulaw_u8 = ((mulaw + 1) / 2 * mu + 0.5).astype(np.uint8)
    return mulaw_u8.tobytes()


def _mulaw_to_pcm(mulaw_bytes: bytes) -> bytes:
    import numpy as np
    mulaw_u8 = np.frombuffer(mulaw_bytes, dtype=np.uint8).astype(np.float32)
    mu = 255.0
    mulaw_norm = (mulaw_u8 / mu) * 2 - 1
    pcm_norm = np.sign(mulaw_norm) * (1.0 / mu) * ((1 + mu) ** np.abs(mulaw_norm) - 1)
    pcm = (pcm_norm * 32768.0).clip(-32768, 32767).astype(np.int16)
    return pcm.tobytes()


# ─── Twilio event builders ────────────────────────────────────────────────────

def _media_event(payload_b64: str, stream_sid: str, seq: int) -> str:
    return json.dumps({
        "event": "media",
        "streamSid": stream_sid,
        "media": {"payload": payload_b64, "sequenceNumber": str(seq)},
    })

def _start_event(stream_sid: str) -> str:
    return json.dumps({
        "event": "start",
        "streamSid": stream_sid,
        "start": {
            "streamSid": stream_sid,
            "callSid": f"CA{stream_sid}",
            "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": SAMPLE_RATE, "channels": CHANNELS},
        }
    })

def _stop_event(stream_sid: str) -> str:
    return json.dumps({
        "event": "stop",
        "streamSid": stream_sid,
        "stop": {"callSid": f"CA{stream_sid}"},
    })


# ─── Main client ──────────────────────────────────────────────────────────────

async def run_client():
    try:
        import pyaudio
    except ImportError:
        print("[ERROR] pyaudio not installed. Run: pip install pyaudio")
        sys.exit(1)
    try:
        import websockets
    except ImportError:
        print("[ERROR] websockets not installed. Run: pip install websockets")
        sys.exit(1)

    stream_sid = uuid.uuid4().hex[:12].upper()

    print(f"""
=======================================================
  Mio AI - Live Mic Test (Twilio Format)
=======================================================
  Server:    {SERVER_URL}
  StreamSid: {stream_sid}
  Mic muted during playback (echo prevention)
=======================================================
  Connecting...
""")

    pa = pyaudio.PyAudio()
    mic_stream = pa.open(
        format=pyaudio.paInt16, channels=CHANNELS, rate=SAMPLE_RATE,
        input=True, frames_per_buffer=CHUNK_FRAMES,
    )
    spk_stream = pa.open(
        format=pyaudio.paInt16, channels=CHANNELS, rate=SAMPLE_RATE,
        output=True, frames_per_buffer=CHUNK_FRAMES,
    )

    # Shared state — mic suppressed while AI is speaking + echo tail
    playback_active = asyncio.Event()   # set = AI speaking, mic muted
    stop_event = asyncio.Event()
    echo_tail_remaining = [0]           # chunks of silence to discard after playback

    print("  Connected! Start speaking... (Ctrl+C to stop)\n")

    async with websockets.connect(SERVER_URL) as ws:
        await ws.send(_start_event(stream_sid))

        async def send_mic_audio():
            """Capture mic → μ-law → base64 → Twilio media events.
            Discards frames while AI is playing (+ echo tail after)."""
            seq = 0
            loop = asyncio.get_event_loop()
            try:
                while not stop_event.is_set():
                    pcm_chunk = await loop.run_in_executor(
                        None, mic_stream.read, CHUNK_FRAMES, False
                    )

                    if playback_active.is_set():
                        # AI is speaking — discard mic input, reset echo tail
                        echo_tail_remaining[0] = ECHO_TAIL_CHUNKS
                        await asyncio.sleep(0)
                        continue

                    if echo_tail_remaining[0] > 0:
                        # AI just finished — keep discarding for echo tail
                        echo_tail_remaining[0] -= 1
                        await asyncio.sleep(0)
                        continue

                    # Normal: send mic audio to server
                    mulaw_chunk = _pcm_to_mulaw(pcm_chunk)
                    payload_b64 = base64.b64encode(mulaw_chunk).decode()
                    await ws.send(_media_event(payload_b64, stream_sid, seq))
                    seq += 1
                    await asyncio.sleep(0)

            except Exception as e:
                if not stop_event.is_set():
                    print(f"[Mic] Error: {e}")

        async def receive_and_play():
            """Receive Twilio media events → μ-law → PCM → speakers.
            Sets playback_active while audio is playing."""
            loop = asyncio.get_event_loop()
            response_buffer = []

            try:
                async for message in ws:
                    if stop_event.is_set():
                        break
                    data = json.loads(message)
                    event = data.get("event", "")

                    if event == "media":
                        payload_b64 = data["media"]["payload"]
                        mulaw_bytes = base64.b64decode(payload_b64)
                        pcm_bytes = _mulaw_to_pcm(mulaw_bytes)
                        response_buffer.append(pcm_bytes)

                    elif event == "media_end" or (event != "media" and response_buffer):
                        # Flush buffered audio when stream pauses
                        if response_buffer:
                            playback_active.set()
                            all_pcm = b"".join(response_buffer)
                            response_buffer.clear()
                            await loop.run_in_executor(None, spk_stream.write, all_pcm)
                            playback_active.clear()

            except Exception as e:
                if not stop_event.is_set():
                    print(f"[Speaker] Error: {e}")

        async def stream_playback():
            """
            Play audio chunks in real time as they arrive from the server.
            Buffers ~200ms before writing to PyAudio to prevent stuttering,
            but DOES NOT wait for the full response to finish generating!
            """
            loop = asyncio.get_event_loop()
            audio_buffer: list[bytes] = []
            
            # Helper to flush buffer to speakers
            async def _flush_buffer():
                if audio_buffer:
                    all_pcm = b"".join(audio_buffer)
                    audio_buffer.clear()
                    playback_active.set()
                    await loop.run_in_executor(None, spk_stream.write, all_pcm)
                    playback_active.clear()

            try:
                async for message in ws:
                    if stop_event.is_set():
                        break
                    data = json.loads(message)
                    event = data.get("event", "")

                    if event == "media":
                        payload_b64 = data["media"]["payload"]
                        mulaw_bytes = base64.b64decode(payload_b64)
                        pcm_bytes = _mulaw_to_pcm(mulaw_bytes)
                        audio_buffer.append(pcm_bytes)
                        
                        # Buffer 10 chunks (200ms) to ensure smooth gapless pyAudio playback.
                        # This fixes the 10s latency bug where it waited for the whole response!
                        if len(audio_buffer) >= 10:
                            await _flush_buffer()

                    elif event == "mark":
                        # Flush any remaining <200ms audio tail
                        await _flush_buffer()

            except Exception as e:
                if not stop_event.is_set():
                    print(f"[Speaker] Stream error: {e}")

        try:
            await asyncio.gather(send_mic_audio(), stream_playback())
        except (KeyboardInterrupt, asyncio.CancelledError):
            pass
        finally:
            stop_event.set()
            playback_active.clear()
            try:
                await ws.send(_stop_event(stream_sid))
            except Exception:
                pass
            print("\n  [OK] Call ended. Goodbye!")

    mic_stream.stop_stream()
    mic_stream.close()
    spk_stream.stop_stream()
    spk_stream.close()
    pa.terminate()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        asyncio.run(run_client())
    except KeyboardInterrupt:
        print("\n  Stopped.")
