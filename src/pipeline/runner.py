"""
Pipeline Runner — Layer 2
Runs the full STT → LLM → TTS pipeline with an audio WAV file as input.
Uses the Layer 1 components directly (no PyAudio/LocalAudioTransport needed for file testing).
In Layer 3, this will be replaced by the WebSocket transport.
"""
import os
import sys
import time
import wave
from dataclasses import dataclass
from typing import Optional

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from dotenv import load_dotenv
load_dotenv()


@dataclass
class PipelineResult:
    """Result from a completed pipeline run."""
    transcription: str = ""
    llm_response: str = ""
    output_wav_path: Optional[str] = None
    latency_ms: float = 0.0
    success: bool = False
    error: Optional[str] = None


async def run_pipeline_from_file(
    input_wav_path: str,
    output_wav_path: Optional[str] = None,
) -> PipelineResult:
    """
    Run the full voice pipeline with a WAV file as input.

    Feeds WAV audio → CartesiaSTT → GroqLLM → CartesiaTTS → output WAV.

    Args:
        input_wav_path: Path to input WAV file (will be transcribed)
        output_wav_path: Path to save TTS output WAV (optional)

    Returns:
        PipelineResult with transcription, response, latency, etc.
    """
    result = PipelineResult()
    start_time = time.time()

    if not os.path.exists(input_wav_path):
        result.error = f"Input WAV not found: {input_wav_path}"
        return result

    # Read input WAV
    with wave.open(input_wav_path, 'rb') as wf:
        sample_rate = wf.getframerate()
        channels = wf.getnchannels()
        pcm_data = wf.readframes(wf.getnframes())

    # Use LocalAudioTransport with the input audio data injected
    # For file-based testing we use a simplified direct API approach
    # that calls the Layer 1 components sequentially (matching Pipecat's flow)
    # This avoids complex transport frame injection while keeping the same services
    try:
        from src.components.stt_component import STTComponent
        from src.components.llm_component import LLMComponent
        from src.components.tts_component import TTSComponent

        # Step 1: STT
        stt = STTComponent()
        with open(input_wav_path, 'rb') as f:
            wav_bytes = f.read()
        transcription = await stt.transcribe_text(wav_bytes, audio_format="wav")
        result.transcription = transcription

        # Step 2: LLM
        llm = LLMComponent()
        response = await llm.generate(transcription)
        result.llm_response = response

        # Step 3: TTS
        tts = TTSComponent()
        if output_wav_path:
            os.makedirs(os.path.dirname(output_wav_path) if os.path.dirname(output_wav_path) else ".", exist_ok=True)
            await tts.synthesize_to_file(response, output_wav_path)
            result.output_wav_path = output_wav_path

        result.latency_ms = (time.time() - start_time) * 1000
        result.success = True

    except Exception as e:
        result.error = str(e)
        result.latency_ms = (time.time() - start_time) * 1000

    return result
