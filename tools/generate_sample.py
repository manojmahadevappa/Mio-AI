"""
generate_sample.py — Generate a test WAV file using TTS for Layer 2 pipeline testing.
This creates data/audio_samples/greeting.wav which can then be fed into pipeline_test.py.

Usage:
    python tools/generate_sample.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from dotenv import load_dotenv
load_dotenv()


async def main():
    from src.components.tts_component import TTSComponent

    output_path = "data/audio_samples/greeting.wav"
    os.makedirs("data/audio_samples", exist_ok=True)

    tts = TTSComponent()
    text = "Hello, how are you doing today?"

    print(f"\n  Generating test audio: \"{text}\"")
    await tts.synthesize_to_file(text, output_path)

    size = os.path.getsize(output_path)
    print(f"  [OK] Saved to: {output_path} ({size:,} bytes)")
    print(f"\n  Now run:")
    print(f"  python tools/pipeline_test.py --input {output_path}\n")


if __name__ == "__main__":
    asyncio.run(main())
