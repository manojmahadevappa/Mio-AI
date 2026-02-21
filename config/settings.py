"""
Project-wide settings loaded from .env
"""
import os
from dotenv import load_dotenv

load_dotenv()

# API Keys
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
CARTESIA_API_KEY = os.getenv("CARTESIA_API_KEY")
CARTESIA_VOICE_ID = os.getenv("CARTESIA_VOICE_ID", "a0e99841-438c-4a64-b679-ae501e7d6091")

# Model IDs
GROQ_MODEL = "llama-3.1-8b-instant"
CARTESIA_STT_MODEL = "ink-whisper"
CARTESIA_TTS_MODEL = "sonic-2"

# Audio settings
SAMPLE_RATE_TELEPHONY = 8000   # Twilio/phone calls
SAMPLE_RATE_STANDARD = 16000   # Standard STT input

def validate_keys():
    missing = []
    if not GROQ_API_KEY:
        missing.append("GROQ_API_KEY")
    if not CARTESIA_API_KEY:
        missing.append("CARTESIA_API_KEY")
    if not CARTESIA_VOICE_ID:
        missing.append("CARTESIA_VOICE_ID")
    if missing:
        raise EnvironmentError(f"Missing required environment variables: {', '.join(missing)}")
    return True
