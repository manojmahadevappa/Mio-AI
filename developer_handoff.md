# Mio AI Voice Pipeline — Developer Handoff

Welcome! This document outlines the current state of the Mio AI Voice Pipeline POC. We have just finished optimizing the complete real-time voice loop (STT → LLM → TTS) over WebSockets. 

Here is exactly what we have built, how the components work together, and where things currently stand.

---

## 1. System Architecture & Live Edge

The system is a real-time voice agent designed to act as a **Dental Clinic Receptionist**. It is designed to be **drop-in compatible with Twilio Media Streams**. 

There are three main "layers" to the app:
1. **Layer 1 (Components):** External API wrappers (STT, LLM, TTS).
2. **Layer 2 (Pipeline):** State machine, session management, and Pipecat (for offline file tests).
3. **Layer 3 (Live Edge):** The FastAPI WebSocket server that actually handles live callers.

**How a live call flows (`src/server/main.py`):**
1. Caller connects via WebSocket (`ws://localhost:8765/ws`).
2. Server immediately streams a welcome greeting via TTS.
3. As the caller speaks, `mic_test_client.py` captures audio in 20ms chunks, base64 encodes it (µ-law 8kHz), and sends it to the server.
4. The server's **AudioAccumulator (VAD)** listens to the audio. When it detects the user has stopped speaking, it packages the audio and fires the pipeline.
5. **STT** transcribes the audio (and detects the language).
6. **LLM** generates the reply.
7. **TTS** streams the audio back to the user in real-time chunks.

---

## 2. Component Details

### 2.1 STT (Speech-to-Text) - `src/components/stt_component.py`
- **Provider:** **Deepgram** (Model: `nova-3`)
- **Why Deepgram?** We recently migrated from Cartesia `ink-whisper` to Deepgram because Deepgram provides **automatic language detection** with near-instant latency (~250ms). 
- **Languages:** It automatically detects English, Hindi, or Kannada on the fly.
- **Input:** 16kHz WAV bytes.
- **Output:** Transcribed text + the detected language code.

### 2.2 LLM (Language Model) - `src/components/llm_component.py`
- **Provider:** **Groq** (Model: `llama-3.1-8b-instant`)
- **Why Groq?** Groq runs on specialized LPU hardware, generating answers in ~200-500ms, which is critical for voice realism.
- **Prompting:** The prompt (`config/prompts.py`) is heavily tuned for a receptionist. It enforces a **1-sentence maximum**, strict appointment booking logic, and multilingual replies (replying in the language detected by the STT).

### 2.3 TTS (Text-to-Speech) - `src/components/tts_component.py`
- **Provider:** **Cartesia** (Model: `sonic-3`)
- **Why Cartesia?** Ultra-realistic, fast voice synthesis. We use `sonic-3` because it inherently supports 42 languages, including Kannada (`kn`).
- **Streaming:** We use Cartesia's **WebSocket streaming API**. As soon as Cartesia generates the first 20ms of audio, it streams it to the server, which immediately streams it to the user. This means the user hears the first syllable within ~200-400ms of the LLM finishing its thought.

### 2.4 VAD (Voice Activity Detection) - `src/server/main.py`
- **Mechanism:** Energy-based RMS accumulator.
- **Dual-Threshold:** 
  - *Start threshold:* Requires 200ms of continuous loud audio (RMS > 400) to confirm the user is actively speaking (debounces keyboard clacks/breathing).
  - *End threshold:* Once speaking is confirmed, requires **300ms of consecutive silence** to trigger the STT. We just tuned this down from 500ms to make the bot feel incredibly snappy.

### 2.5 Live Mic / WebSocket Client - `tools/mic_test_client.py`
- **Purpose:** A local Python script that simulates a Twilio phone call. It connects to the server and handles your physical microphone and speakers.
- **Echo Cancellation Guard:** Because you are likely testing this on a laptop with speakers (not headphones), the mic would normally hear the bot speaking and trigger an infinite echo loop. 
  - To solve this, `mic_test_client.py` sets a `playback_active` flag while the speaker is outputting audio, actively blackholing your microphone input until the bot finishes talking (plus a 500ms echo tail).

### 2.6 Pipecat Integration - `src/pipeline/builder.py`
- **Purpose:** Pipecat is a framework for building conversational agents. We originally used it heavily in Layer 2 for offline file-to-file testing.
- **Current Status:** While Pipecat handles our offline tests beautifully (`pipeline_test.py`), our live Layer 3 WebSocket server (`main.py`) actually bypasses Pipecat in favor of a custom, highly-optimized async loop. This gave us total control over the Twilio packet byte-timing and VAD thresholds.

---

## 3. How to Run It

You need two terminals.

**Terminal 1 (The Server):**
```bash
python src/server/main.py
```
*This starts the FastAPI server on port 8765.*

**Terminal 2 (The Caller):**
```bash
python tools/mic_test_client.py
```
*This grabs your mic/speakers and dials into localhost:8765.*

---

## 4. Where to find things

- `config/prompts.py` — Edit Mia's personality, prices, availability, and strict rules here.
- `src/server/main.py` — The core logic loop. If you want to tweak how long she waits before replying (VAD), modify `END_SILENCE_CHUNKS` here.
- `src/components/*` — The API wrappers. If you change a model or add an API key, do it here.
- `tools/poc_v2_test_suite.py` — A massive automated test suite that tests guardrails, reasoning, and latency end-to-end. 

## 5. What Was Just Fixed (For Context)
Before handoff, we resolved two major issues:
1. **The 10-second latency bug:** `mic_test_client.py` was artificially buffering the *entire* audio output before playing it. We rewrote it to play the bytes locally in real-time as they stream in.
2. **Booking flow omissions:** The LLM was jumping the gun and asking for names when users just asked for hours. The prompt was rewritten to only trigger the full 3-step booking flow if the user explicitly says they want an appointment.

Everything is currently fully functional, multilingual, and pushed to `main` on GitHub. Good luck!
