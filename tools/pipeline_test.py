"""
pipeline_test.py — Layer 2 CLI tool
Run the full voice pipeline with a pre-recorded WAV file.

Usage:
    python tools/pipeline_test.py --input data/audio_samples/greeting.wav
    python tools/pipeline_test.py --input data/audio_samples/greeting.wav --output data/my_response.wav
"""
import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from dotenv import load_dotenv
load_dotenv()


async def main():
    parser = argparse.ArgumentParser(description="Mio AI — Layer 2 Pipeline Test")
    parser.add_argument(
        "--input", "-i",
        required=True,
        help="Path to input WAV file to transcribe"
    )
    parser.add_argument(
        "--output", "-o",
        default="data/output_pipeline_test.wav",
        help="Path to save TTS output WAV (default: data/output_pipeline_test.wav)"
    )
    args = parser.parse_args()

    input_path = args.input
    output_path = args.output

    if not os.path.exists(input_path):
        print(f"\n[ERROR] Input file not found: {input_path}")
        print("   Tip: run 'python tools/generate_sample.py' to create a test WAV")
        sys.exit(1)

    print(f"\n{'='*55}")
    print(f"  Mio AI — Pipeline Test")
    print(f"{'='*55}")
    print(f"  Input:  {input_path}")
    print(f"  Output: {output_path}")
    print(f"{'='*55}\n")

    print("  Running pipeline... (STT --> LLM --> TTS)")

    from src.pipeline.runner import run_pipeline_from_file
    result = await run_pipeline_from_file(input_path, output_path)

    print()
    if result.success:
        print(f"  [OK]  Transcription : \"{result.transcription}\"")
        print(f"  [OK]  LLM Response  : \"{result.llm_response}\"")
        if result.output_wav_path:
            size = os.path.getsize(result.output_wav_path)
            print(f"  [OK]  TTS Audio     : {result.output_wav_path} ({size:,} bytes)")
        print(f"  [OK]  Latency       : {result.latency_ms:.0f}ms")
    else:
        print(f"  [FAIL]  Pipeline failed: {result.error}")
        sys.exit(1)

    print(f"\n{'='*55}")
    print(f"  Layer 2 pipeline test complete!")
    print(f"  Play {output_path} to hear Mio's response.")
    print(f"{'='*55}\n")


if __name__ == "__main__":
    import sys
    # On Windows with Python 3.10, asyncio's default ProactorEventLoop emits
    # a harmless "RuntimeError: Event loop is closed" on cleanup when httpx
    # connections are garbage-collected after the loop ends.
    # Switching to SelectorEventLoop avoids this entirely.
    if sys.platform == "win32":
        import asyncio
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
