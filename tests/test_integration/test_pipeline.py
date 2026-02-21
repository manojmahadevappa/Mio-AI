"""
Integration tests for Layer 2 — Pipeline Integration
Tests the full end-to-end flow and supporting services.
"""
import asyncio
import io
import os
import sys
import wave

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))


# ─── Helpers ─────────────────────────────────────────────────────────────────

def make_wav_file(path: str, duration_ms: int = 2000, sample_rate: int = 16000):
    """Write a sine-wave WAV file to disk for testing."""
    os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
    n = int(sample_rate * duration_ms / 1000)
    t = np.linspace(0, duration_ms / 1000, n, endpoint=False)
    audio = (np.sin(2 * np.pi * 440 * t) * 10000).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio.tobytes())


# ─── Session Manager Tests ────────────────────────────────────────────────────

class TestSessionManager:
    def test_create_session_returns_session(self):
        from src.services.session_manager import SessionManager
        mgr = SessionManager()
        session = mgr.create_session()
        assert session is not None
        assert session.session_id is not None

    def test_create_session_has_system_prompt(self):
        from src.services.session_manager import SessionManager
        mgr = SessionManager()
        session = mgr.create_session()
        # First message should be the system prompt
        assert len(session.messages) == 1
        assert session.messages[0]["role"] == "system"

    def test_get_session_returns_correct_session(self):
        from src.services.session_manager import SessionManager
        mgr = SessionManager()
        session = mgr.create_session("test-123")
        retrieved = mgr.get_session("test-123")
        assert retrieved is session

    def test_get_nonexistent_session_returns_none(self):
        from src.services.session_manager import SessionManager
        mgr = SessionManager()
        assert mgr.get_session("does-not-exist") is None

    def test_destroy_session(self):
        from src.services.session_manager import SessionManager
        mgr = SessionManager()
        mgr.create_session("to-destroy")
        assert mgr.destroy_session("to-destroy") is True
        assert mgr.get_session("to-destroy") is None

    def test_active_session_count(self):
        from src.services.session_manager import SessionManager
        mgr = SessionManager()
        mgr.create_session("s1")
        mgr.create_session("s2")
        assert mgr.active_session_count() == 2

    def test_session_add_message(self):
        from src.services.session_manager import SessionManager
        mgr = SessionManager()
        session = mgr.create_session()
        session.add_message("user", "Hello!")
        assert session.messages[-1] == {"role": "user", "content": "Hello!"}

    def test_get_or_create_session(self):
        from src.services.session_manager import SessionManager
        mgr = SessionManager()
        s1 = mgr.get_or_create_session("my-id")
        s2 = mgr.get_or_create_session("my-id")  # should return same
        assert s1 is s2


# ─── State Machine Tests ──────────────────────────────────────────────────────

class TestStateMachine:
    def test_initial_state_is_idle(self):
        from src.services.state_machine import ConversationStateMachine, State
        sm = ConversationStateMachine()
        assert sm.state == State.IDLE

    def test_valid_transition_idle_to_listening(self):
        from src.services.state_machine import ConversationStateMachine, State
        sm = ConversationStateMachine()
        assert sm.transition_to(State.LISTENING) is True
        assert sm.state == State.LISTENING

    def test_invalid_transition_returns_false(self):
        from src.services.state_machine import ConversationStateMachine, State
        sm = ConversationStateMachine()
        # Cannot go from IDLE directly to RESPONDING
        assert sm.transition_to(State.RESPONDING) is False
        assert sm.state == State.IDLE

    def test_full_conversation_cycle(self):
        from src.services.state_machine import ConversationStateMachine, State
        sm = ConversationStateMachine()
        assert sm.transition_to(State.LISTENING)
        assert sm.transition_to(State.TRANSCRIBING)
        assert sm.transition_to(State.PROCESSING)
        assert sm.transition_to(State.RESPONDING)
        assert sm.transition_to(State.IDLE)
        assert sm.state == State.IDLE

    def test_interrupt_during_responding(self):
        from src.services.state_machine import ConversationStateMachine, State
        sm = ConversationStateMachine()
        sm.transition_to(State.LISTENING)
        sm.transition_to(State.TRANSCRIBING)
        sm.transition_to(State.PROCESSING)
        sm.transition_to(State.RESPONDING)
        assert sm.interrupt() is True
        assert sm.state == State.LISTENING

    def test_interrupt_fails_when_not_responding(self):
        from src.services.state_machine import ConversationStateMachine, State
        sm = ConversationStateMachine()
        sm.transition_to(State.LISTENING)
        assert sm.interrupt() is False  # Not in RESPONDING

    def test_on_enter_callback(self):
        from src.services.state_machine import ConversationStateMachine, State
        sm = ConversationStateMachine()
        entered = []
        sm.on_enter(State.LISTENING, lambda prev, curr: entered.append(curr))
        sm.transition_to(State.LISTENING)
        assert State.LISTENING in entered

    def test_reset_returns_to_idle(self):
        from src.services.state_machine import ConversationStateMachine, State
        sm = ConversationStateMachine()
        sm.transition_to(State.LISTENING)
        sm.reset()
        assert sm.state == State.IDLE


# ─── Full Pipeline Flow Test ──────────────────────────────────────────────────

@pytest.mark.asyncio
class TestPipelineFlow:
    async def test_full_pipeline_with_wav_input(self):
        """
        End-to-end test: WAV file → STT → LLM → TTS → output WAV
        """
        from src.pipeline.runner import run_pipeline_from_file

        input_path = "data/audio_samples/test_greeting.wav"
        output_path = "data/output_integration_test.wav"
        make_wav_file(input_path)

        result = await run_pipeline_from_file(input_path, output_path)

        assert result.success, f"Pipeline failed: {result.error}"
        assert isinstance(result.transcription, str)
        assert isinstance(result.llm_response, str)
        assert len(result.llm_response) > 0
        assert result.latency_ms > 0
        assert os.path.exists(output_path)
        print(f"\n  ✓ Transcription: \"{result.transcription}\"")
        print(f"  ✓ Response:      \"{result.llm_response}\"")
        print(f"  ✓ Latency:       {result.latency_ms:.0f}ms")

    async def test_pipeline_missing_input_returns_error(self):
        from src.pipeline.runner import run_pipeline_from_file
        result = await run_pipeline_from_file("nonexistent.wav")
        assert result.success is False
        assert result.error is not None
