"""
Pipeline Builder — Layer 2
Constructs the complete Pipecat voice pipeline:
  transport.input() → CartesiaSTT → user_aggregator → GroqLLM → CartesiaTTS → transport.output() → assistant_aggregator
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from dotenv import load_dotenv
load_dotenv()

from pipecat.pipeline.pipeline import Pipeline
from pipecat.processors.aggregators.openai_llm_context import OpenAILLMContext
from pipecat.services.cartesia import CartesiaSTTService, CartesiaTTSService
from pipecat.services.groq import GroqLLMService

from config.prompts import SYSTEM_PROMPT
from config.settings import (
    CARTESIA_API_KEY,
    CARTESIA_VOICE_ID,
    CARTESIA_TTS_MODEL,
    GROQ_API_KEY,
    GROQ_MODEL,
)


def build_services():
    """
    Instantiate all three Pipecat AI services.
    Returns (stt, llm, tts) tuple.
    """
    stt = CartesiaSTTService(
        api_key=CARTESIA_API_KEY,
    )

    llm = GroqLLMService(
        api_key=GROQ_API_KEY,
        model="llama-3.1-8b-instant",
    )

    tts = CartesiaTTSService(
        api_key=CARTESIA_API_KEY,
        voice_id=CARTESIA_VOICE_ID,
        model=CARTESIA_TTS_MODEL,
    )

    return stt, llm, tts


def build_context(extra_messages: list = None) -> tuple:
    """
    Build OpenAILLMContext with the system prompt and create aggregator pair.

    Returns:
        (context, aggregators) where aggregators.user() and aggregators.assistant()
        are the frame processors to add to the pipeline.
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if extra_messages:
        messages.extend(extra_messages)

    context = OpenAILLMContext(messages=messages)

    # llm.create_context_aggregator creates the user/assistant aggregator pair
    # We need the llm instance for this, so we build it here
    llm = GroqLLMService(api_key=GROQ_API_KEY, model=GROQ_MODEL)
    aggregators = llm.create_context_aggregator(context)

    return context, aggregators, llm


def build_pipeline(transport, extra_messages: list = None) -> tuple:
    """
    Build the complete Pipecat voice pipeline.

    Args:
        transport: A Pipecat transport object (provides .input() and .output() processors)
        extra_messages: Optional list of additional messages to seed the context

    Returns:
        (pipeline, context, llm) tuple so the runner can queue frames and inspect context
    """
    stt, _, tts = build_services()
    context, aggregators, llm = build_context(extra_messages)

    pipeline = Pipeline([
        transport.input(),            # Audio frames in (from file or mic)
        stt,                          # CartesiaSTTService → TranscriptionFrame
        aggregators.user(),           # Adds transcription to LLMContext
        llm,                          # GroqLLMService → LLM text response
        tts,                          # CartesiaTTSService → AudioRawFrame
        transport.output(),           # AudioRawFrame → output (file or speakers)
        aggregators.assistant(),      # Adds response text to LLMContext
    ])

    return pipeline, context, llm
