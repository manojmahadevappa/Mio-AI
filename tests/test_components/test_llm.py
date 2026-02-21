"""
Unit tests for LLM Component — Layer 1
Tests Groq llama-3.3-70b-versatile response generation and conversation history.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

import pytest

from src.components.llm_component import LLMComponent


@pytest.mark.asyncio
class TestLLMComponent:
    def test_init_with_env_key(self):
        """Should initialize without raising if GROQ_API_KEY is set."""
        llm = LLMComponent()
        assert llm.api_key is not None
        assert llm.model == "llama-3.3-70b-versatile"
        # Should start with system prompt in history
        assert llm.history[0]["role"] == "system"

    async def test_generate_returns_string(self):
        """Calling generate() should return a non-empty string."""
        llm = LLMComponent()
        response = await llm.generate("Hello! How are you?")
        assert isinstance(response, str), f"Expected str, got: {type(response)}"
        assert len(response) > 0, "Response was empty"
        print(f"\n  ✓ LLM said: {response}")

    async def test_history_updated_after_generate(self):
        """After generate(), history should contain user and assistant messages."""
        llm = LLMComponent()
        await llm.generate("What is the capital of France?")
        # history: [system, user, assistant]
        assert len(llm.history) == 3
        assert llm.history[1]["role"] == "user"
        assert llm.history[2]["role"] == "assistant"

    async def test_multi_turn_conversation(self):
        """Multiple generate() calls should build up conversation context."""
        llm = LLMComponent()
        await llm.generate("My name is Alex.")
        response = await llm.generate("What is my name?")
        assert isinstance(response, str)
        assert len(llm.history) == 5  # system + 2 user + 2 assistant
        print(f"\n  ✓ Multi-turn response: {response}")

    def test_reset_history(self):
        """reset_history() should clear messages but keep system prompt."""
        llm = LLMComponent()
        llm.history.append({"role": "user", "content": "test"})
        llm.reset_history()
        assert len(llm.history) == 1
        assert llm.history[0]["role"] == "system"
