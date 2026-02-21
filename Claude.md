# CLAUDE.md - Three-Layer Development Approach

## Overview
This document outlines a **three-layer incremental approach** to building the Pipecat Voice Pipeline POC. Each layer builds upon the previous one, allowing for testing and validation at every stage.

---

## 🎯 Three-Layer Strategy

```
LAYER 1: Core Components (Foundation)
    ↓ (Test & Validate)
LAYER 2: Pipeline Integration (Connection)
    ↓ (Test & Validate)
LAYER 3: Real-Time Interface (Production-Ready)
    ✓ (Complete POC)
```

---

# LAYER 1: Core Components (Foundation)

## Objective
Build and test individual components in isolation. Each component should work independently before integration.

## Components to Build

### 1.1 Audio Processor
**File**: `src/services/audio_processor.py`

**Purpose**: Handle audio format conversions
- μ-law ↔ PCM conversion
- Sample rate conversion (8kHz ↔ 16kHz)
- Base64 encoding/decoding

**Test**: 
```python
# Test with sample audio file
audio = AudioProcessor()
mulaw = audio.pcm_to_mulaw(pcm_data)
pcm = audio.mulaw_to_pcm(mulaw)
assert pcm == original_pcm  # Verify round-trip
```

### 1.2 STT Component (Cartesia Ink Whisper)
**File**: `src/components/stt_component.py`

**Purpose**: Convert audio to text
- Initialize Cartesia Ink Whisper client
- Handle audio frames
- Return transcription with timestamps

**Test**:
```python
# Test with sample audio
stt = InkWhisperSTT(api_key)
text = await stt.transcribe(audio_file)
print(f"Transcribed: {text}")
```

### 1.3 LLM Component (Groq)
**File**: `src/components/llm_component.py`

**Purpose**: Generate conversational responses
- Initialize Groq client
- Manage conversation context
- Stream responses

**Test**:
```python
# Test with sample text
llm = GroqLLM(api_key)
response = await llm.generate("Hello, how are you?")
print(f"Response: {response}")
```

### 1.4 TTS Component (Cartesia Sonic)
**File**: `src/components/tts_component.py`

**Purpose**: Convert text to speech
- Initialize Cartesia Sonic client
- Handle text input
- Return audio frames

**Test**:
```python
# Test with sample text
tts = CartesiaSonicTTS(api_key)
audio = await tts.synthesize("Hello, I'm your AI assistant")
# Save and play audio to verify
```

## Layer 1 Deliverables
```
✅ audio_processor.py - Tested with sample files
✅ stt_component.py - Transcribes test audio correctly
✅ llm_component.py - Generates relevant responses
✅ tts_component.py - Produces clear audio output
✅ Unit tests for each component
✅ Sample data and test scripts
```

## Layer 1 Testing
```bash
# Test each component independently
python tests/test_components/test_audio_processor.py
python tests/test_components/test_stt.py
python tests/test_components/test_llm.py
python tests/test_components/test_tts.py
```

## Layer 1 Success Criteria
- ✅ Audio formats convert correctly (no distortion)
- ✅ STT transcribes speech accurately (>90% accuracy)
- ✅ LLM generates contextually relevant responses
- ✅ TTS produces natural-sounding speech
- ✅ All components handle errors gracefully

---

# LAYER 2: Pipeline Integration (Connection)

## Objective
Connect components using Pipecat framework and test the complete flow with pre-recorded audio.

## Components to Build

### 2.1 Pipecat Pipeline Builder
**File**: `src/pipeline/builder.py`

**Purpose**: Construct and configure the Pipecat pipeline
- Chain components together
- Configure data flow
- Set up frame processors

**Implementation**:
```python
class PipelineBuilder:
    def build_voice_pipeline(self):
        # Create pipeline
        pipeline = Pipeline()
        
        # Add components in order
        pipeline.add(AudioInputProcessor())
        pipeline.add(InkWhisperSTT())
        pipeline.add(GroqLLM())
        pipeline.add(CartesiaSonicTTS())
        pipeline.add(AudioOutputProcessor())
        
        return pipeline
```

### 2.2 Pipeline Runner
**File**: `src/pipeline/runner.py`

**Purpose**: Execute the pipeline with input data
- Load audio input
- Run through pipeline
- Collect output
- Handle errors

### 2.3 Session Manager
**File**: `src/services/session_manager.py`

**Purpose**: Manage conversation sessions
- Create/destroy sessions
- Store conversation context
- Handle multiple concurrent sessions

### 2.4 State Machine
**File**: `src/services/state_machine.py`

**Purpose**: Manage conversation states
- LISTENING → TRANSCRIBING → PROCESSING → RESPONDING → LISTENING
- Handle interruptions
- Manage turn-taking

## Layer 2 Deliverables
```
✅ builder.py - Constructs complete pipeline
✅ runner.py - Executes pipeline end-to-end
✅ session_manager.py - Handles multiple sessions
✅ state_machine.py - Manages conversation flow
✅ Integration tests with sample audio files
✅ End-to-end test showing: Audio → Text → Response → Audio
```

## Layer 2 Testing
```bash
# Test with pre-recorded audio
python tools/pipeline_test.py --input data/audio_samples/greeting.wav

# Expected output:
# 1. Transcription: "Hello, how are you?"
# 2. LLM Response: "Hello! I'm doing well, thank you..."
# 3. TTS Audio: [generated_response.wav]
```

## Layer 2 Test Script
**File**: `tools/pipeline_test.py`

```python
async def test_pipeline():
    # Build pipeline
    builder = PipelineBuilder()
    pipeline = builder.build_voice_pipeline()
    
    # Load test audio
    audio = load_audio("data/audio_samples/greeting.wav")
    
    # Run pipeline
    result = await pipeline.run(audio)
    
    # Verify output
    print(f"Transcription: {result.transcription}")
    print(f"LLM Response: {result.llm_response}")
    print(f"TTS Audio saved to: {result.audio_path}")
    
    # Play audio
    play_audio(result.audio_path)
```

## Layer 2 Success Criteria
- ✅ Complete flow: Audio Input → STT → LLM → TTS → Audio Output
- ✅ Transcription matches spoken content
- ✅ LLM response is contextually appropriate
- ✅ TTS audio is clear and natural
- ✅ Total latency < 3 seconds (measured)
- ✅ Pipeline handles errors without crashing
- ✅ Multiple test conversations work correctly

---

# LAYER 3: Real-Time Interface (Production-Ready)

## Objective
Add WebSocket server and real-time microphone testing. Make it production-ready with Twilio compatibility.

## Components to Build

### 3.1 WebSocket Server
**File**: `src/server/main.py`

**Purpose**: FastAPI server with WebSocket endpoint
- Accept WebSocket connections
- Parse Twilio message format
- Route to pipeline
- Stream responses back

**Implementation**:
```python
from fastapi import FastAPI, WebSocket
from fastapi.websockets import WebSocketDisconnect

app = FastAPI()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    session = SessionManager.create_session()
    
    try:
        while True:
            # Receive Twilio-format message
            data = await websocket.receive_json()
            
            if data["event"] == "start":
                await handle_start(session, data)
            elif data["event"] == "media":
                await handle_media(session, data, websocket)
            elif data["event"] == "stop":
                await handle_stop(session)
                break
    except WebSocketDisconnect:
        SessionManager.cleanup(session)
```

### 3.2 WebSocket Transport Layer
**File**: `src/components/transport.py`

**Purpose**: Bridge WebSocket and Pipecat pipeline
- Convert WebSocket messages to Pipecat frames
- Convert Pipecat frames to WebSocket messages
- Handle bidirectional streaming

### 3.3 Twilio Message Parser
**File**: `src/server/twilio_parser.py`

**Purpose**: Parse Twilio-specific message formats
- Extract audio payload
- Decode base64
- Convert μ-law to PCM
- Handle metadata

### 3.4 Microphone Test Client
**File**: `tools/mic_test_client.py`

**Purpose**: Real-time testing with microphone
- Capture microphone audio
- Convert to Twilio format
- Send via WebSocket
- Play responses through speakers

**Implementation**:
```python
class MicrophoneClient:
    async def start(self):
        async with websockets.connect('ws://localhost:8765/ws') as ws:
            # Send start event
            await self.send_start_event(ws)
            
            # Create concurrent tasks
            mic_task = asyncio.create_task(self.capture_audio(ws))
            speaker_task = asyncio.create_task(self.play_responses(ws))
            
            await asyncio.gather(mic_task, speaker_task)
    
    async def capture_audio(self, ws):
        # Capture from microphone
        # Convert to μ-law + base64
        # Send media events
        pass
    
    async def play_responses(self, ws):
        # Receive media events
        # Decode and convert audio
        # Play through speakers
        pass
```

### 3.5 Health & Monitoring
**File**: `src/server/routes.py`

**Purpose**: HTTP endpoints for monitoring
- `/health` - Server health check
- `/metrics` - Performance metrics
- `/sessions` - Active session count

## Layer 3 Deliverables
```
✅ main.py - FastAPI WebSocket server
✅ transport.py - WebSocket ↔ Pipecat bridge
✅ twilio_parser.py - Message format handling
✅ mic_test_client.py - Real-time microphone testing
✅ routes.py - Health and monitoring endpoints
✅ Complete integration tests
✅ Performance benchmarks
✅ Documentation
```

## Layer 3 Testing

### 3.1 WebSocket Server Test
```bash
# Terminal 1: Start server
python src/server/main.py
# Server running on ws://localhost:8765/ws

# Terminal 2: Test with simulator
python tools/twilio_simulator.py
```

### 3.2 Microphone Real-Time Test
```bash
# Terminal 1: Start server
python src/server/main.py

# Terminal 2: Start microphone client
python tools/mic_test_client.py
# 🎤 Start speaking...
```

### 3.3 Load Testing
```bash
# Test concurrent sessions
python tests/test_integration/load_test.py --sessions 10
```

## Layer 3 Success Criteria
- ✅ WebSocket server handles connections reliably
- ✅ Twilio message format parsed correctly
- ✅ Real-time microphone → pipeline → speakers works
- ✅ Latency < 2 seconds for complete interaction
- ✅ No audio dropouts or glitches
- ✅ Handles interruptions gracefully
- ✅ Multiple concurrent sessions supported
- ✅ Server uptime > 99% during testing
- ✅ Proper error handling and recovery
- ✅ Ready for Twilio integration

---

# Development Workflow

## Step-by-Step Process

### Week 1: Layer 1 (Core Components)
```
Day 1-2: Setup + Audio Processor
├── Create project structure
├── Install dependencies
├── Implement audio_processor.py
└── Test with sample files

Day 3-4: STT + LLM Components
├── Implement stt_component.py
├── Test with audio samples
├── Implement llm_component.py
└── Test with text inputs

Day 5-6: TTS Component
├── Implement tts_component.py
├── Test audio generation
├── Write unit tests
└── Documentation

Day 7: Integration Prep
├── Review all components
├── Fix any issues
└── Prepare for Layer 2
```

### Week 2: Layer 2 (Pipeline Integration)
```
Day 1-2: Pipeline Builder
├── Study Pipecat framework
├── Implement builder.py
├── Connect components
└── Test basic flow

Day 3-4: Runner + Session Management
├── Implement runner.py
├── Implement session_manager.py
├── Test with sample audio
└── Measure latency

Day 5-6: State Machine
├── Implement state_machine.py
├── Test conversation flows
├── Handle edge cases
└── Integration tests

Day 7: End-to-End Testing
├── Test complete pipeline
├── Optimize performance
├── Fix bugs
└── Prepare for Layer 3
```

### Week 3: Layer 3 (Real-Time Interface)
```
Day 1-2: WebSocket Server
├── Implement FastAPI server
├── Implement WebSocket endpoint
├── Implement transport.py
└── Basic testing

Day 3-4: Twilio Integration
├── Implement twilio_parser.py
├── Test with simulator
├── Implement mic_test_client.py
└── Real-time testing

Day 5-6: Polish & Optimization
├── Performance tuning
├── Error handling
├── Monitoring endpoints
└── Load testing

Day 7: Documentation & Handoff
├── Complete documentation
├── Demo video/recording
├── Deployment guide
└── POC complete! 🎉
```

---

# Testing Checkpoints

## After Layer 1
```bash
# Verify each component works
✓ Audio converts correctly
✓ STT transcribes accurately
✓ LLM generates responses
✓ TTS produces speech

# Decision Point: Proceed to Layer 2?
```

## After Layer 2
```bash
# Verify pipeline flow
✓ End-to-end flow works
✓ Audio → Text → Response → Audio
✓ Latency is acceptable
✓ Handles errors gracefully

# Decision Point: Proceed to Layer 3?
```

## After Layer 3
```bash
# Verify production readiness
✓ Real-time microphone works
✓ WebSocket server stable
✓ Twilio format compatible
✓ Performance acceptable

# Decision Point: Ready for deployment?
```

---

# Claude's Role in Each Layer

## Layer 1: Component Development
```
Claude will:
1. Implement each component file
2. Write unit tests
3. Create test scripts
4. Debug issues
5. Optimize code
```

## Layer 2: Integration
```
Claude will:
1. Build Pipecat pipeline
2. Connect components
3. Write integration tests
4. Measure performance
5. Tune parameters
```

## Layer 3: Real-Time Interface
```
Claude will:
1. Build WebSocket server
2. Create test clients
3. Handle edge cases
4. Optimize latency
5. Document everything
```

---

# Communication Protocol

## What You Need to Tell Claude

### Starting a Layer
```
"Let's start Layer X"
or
"Begin [specific component name]"
```

### During Development
```
"Test this component"
"Fix the error in [file]"
"Optimize latency"
"Add error handling"
```

### Moving Between Layers
```
"Layer X complete, proceed to Layer Y"
or
"Something isn't working in Layer X"
```

## What Claude Will Provide

### For Each Component
1. **Complete implementation code**
2. **Test script**
3. **Example usage**
4. **Expected output**

### For Each Layer
1. **Summary of what was built**
2. **Test results**
3. **Known issues (if any)**
4. **Ready to proceed? (Y/N)**

---

# File Creation Strategy

## Layer 1 Files (8-10 files)
```
src/services/audio_processor.py
src/components/stt_component.py
src/components/llm_component.py
src/components/tts_component.py
tests/test_components/test_audio_processor.py
tests/test_components/test_stt.py
tests/test_components/test_llm.py
tests/test_components/test_tts.py
config/settings.py
config/prompts.py
```

## Layer 2 Files (6-8 files)
```
src/pipeline/builder.py
src/pipeline/runner.py
src/services/session_manager.py
src/services/state_machine.py
tests/test_integration/test_pipeline.py
tools/pipeline_test.py
data/audio_samples/[test files]
```

## Layer 3 Files (8-10 files)
```
src/server/main.py
src/server/websocket.py
src/server/routes.py
src/server/twilio_parser.py
src/components/transport.py
tools/mic_test_client.py
tools/twilio_simulator.py
tests/test_integration/load_test.py
docs/deployment.md
```

**Total: ~25-30 files across all layers**

---

# Success Metrics

## Layer 1 Metrics
- Component test pass rate: 100%
- Audio conversion accuracy: 100%
- STT accuracy: >90%
- LLM response quality: Contextually relevant
- TTS audio quality: Clear and natural

## Layer 2 Metrics
- Pipeline success rate: >95%
- End-to-end latency: <3 seconds
- Error recovery: Automatic
- Test conversation success: 100%

## Layer 3 Metrics
- WebSocket uptime: >99%
- Real-time latency: <2 seconds
- Concurrent sessions: 10+
- Audio quality: No dropouts
- Twilio compatibility: 100%

---

# Risk Mitigation

## Layer 1 Risks
| Risk | Mitigation |
|------|------------|
| API keys invalid | Validate before coding |
| Audio format issues | Test with multiple samples |
| Component failures | Comprehensive error handling |

## Layer 2 Risks
| Risk | Mitigation |
|------|------------|
| Pipecat complexity | Study docs first, simple pipeline |
| High latency | Profile and optimize |
| Integration bugs | Incremental testing |

## Layer 3 Risks
| Risk | Mitigation |
|------|------------|
| WebSocket instability | Connection pooling, retries |
| Audio sync issues | Buffering and timestamps |
| Microphone permissions | Clear setup instructions |

---

# When to Ask for Help

## You Should Interrupt If:
1. ❌ Tests are failing repeatedly
2. ❌ Latency is >5 seconds
3. ❌ Audio quality is poor
4. ❌ Can't get microphone working
5. ❌ Unclear about next steps

## Keep Going If:
1. ✅ Tests pass but with warnings
2. ✅ Minor bugs you can describe
3. ✅ Need small tweaks
4. ✅ Want to add features

---

# Ready to Start?

## Next Command
```
"Let's start Layer 1 - begin with the project structure and audio_processor.py"
```

This will:
1. Create the complete directory structure
2. Set up configuration files
3. Implement audio_processor.py
4. Create tests
5. Verify it works

Then we'll proceed component by component through all three layers!

---

# Quick Reference

```
LAYER 1: Build components individually → Test each one
LAYER 2: Connect with Pipecat → Test full pipeline  
LAYER 3: Add WebSocket + Microphone → Test real-time

Each layer must pass tests before moving to the next.
Claude will guide you through each step.
You can test with your voice in Layer 3!
```

**Let's build this! 🚀**