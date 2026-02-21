"""
LLM Component — Layer 1
Thin wrapper around Pipecat's GroqLLMService for isolated testing.
Uses Groq llama-3.3-70b-versatile for fast conversational responses.
"""
import os
from typing import List, Dict

from dotenv import load_dotenv

load_dotenv()

from config.prompts import SYSTEM_PROMPT


class LLMComponent:
    """
    LLM component using Groq via the Groq SDK directly (for isolated testing).
    In Layer 2, GroqLLMService will be used directly in the Pipecat pipeline.
    """

    def __init__(self, api_key: str = None, model: str = None):
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        if not self.api_key:
            raise ValueError("GROQ_API_KEY not set")

        self.model = model or "llama-3.1-8b-instant"
        self.history: List[Dict[str, str]] = [
            {"role": "system", "content": SYSTEM_PROMPT}
        ]

    async def generate(self, user_message: str) -> str:
        """
        Generate a response to user_message, maintaining conversation history.

        Args:
            user_message: The user's text input

        Returns:
            The assistant's response as a string
        """
        from groq import AsyncGroq

        self.history.append({"role": "user", "content": user_message})

        client = AsyncGroq(api_key=self.api_key)
        response = await client.chat.completions.create(
            model=self.model,
            messages=self.history,
            temperature=0.7,
            max_tokens=1024,
        )

        assistant_message = response.choices[0].message.content
        self.history.append({"role": "assistant", "content": assistant_message})
        return assistant_message

    def reset_history(self):
        """Reset conversation history (keep system prompt)."""
        self.history = [{"role": "system", "content": SYSTEM_PROMPT}]

    def get_history(self) -> List[Dict[str, str]]:
        """Return a copy of the current conversation history."""
        return list(self.history)


def get_pipecat_llm_service():
    """
    Returns a configured GroqLLMService for use in Pipecat pipelines (Layer 2+).
    Import this in the pipeline builder.
    """
    from pipecat.services.groq import GroqLLMService

    return GroqLLMService(
        api_key=os.getenv("GROQ_API_KEY"),
        model="llama-3.3-70b-versatile",
        params=GroqLLMService.InputParams(
            temperature=0.7,
            max_completion_tokens=1024,
        ),
    )
