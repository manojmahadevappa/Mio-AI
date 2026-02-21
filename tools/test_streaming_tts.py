"""Quick smoke test for Cartesia streaming TTS."""
import asyncio
import sys
import time

sys.path.insert(0, ".")
from src.components.tts_component import TTSComponent


async def test_streaming():
    tts = TTSComponent()
    total = 0
    first_chunk_ms = None
    t0 = time.time()

    print("Testing Cartesia streaming TTS...")
    async for chunk in tts.synthesize_stream(
        "Hello, welcome to Bright Smile Dental Clinic.",
        sample_rate=8000,
    ):
        if first_chunk_ms is None:
            first_chunk_ms = (time.time() - t0) * 1000
            print(f"  First chunk: {first_chunk_ms:.0f}ms  ({len(chunk)} bytes)")
        total += len(chunk)

    total_ms = (time.time() - t0) * 1000
    print(f"  Total bytes: {total}")
    print(f"  Full synthesis time: {total_ms:.0f}ms")
    print(f"  Audio duration: {total / 2 / 8000 * 1000:.0f}ms")
    print("OK - streaming TTS works!")


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(test_streaming())
