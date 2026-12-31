
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

# Load environment variables from backend/.env
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH)

API_KEY = os.getenv("ELEVENLABS_API_KEY")
VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID")
MODEL_ID = os.getenv(
    "ELEVENLABS_MODEL_ID",
    "eleven_multilingual_v2"
)


def generate_speech(text):
    if not API_KEY:
        raise RuntimeError("ElevenLabs API key missing in backend/.env")

    if not VOICE_ID:
        raise RuntimeError("ElevenLabs Voice ID missing in backend/.env")

    if not text or not text.strip():
        raise ValueError("Text cannot be empty")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}"

    response = requests.post(
        url,
        headers={
            "xi-api-key": API_KEY,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg"
        },
        json={
            "text": text[:5000],
            "model_id": MODEL_ID,
            "voice_settings": {
                "stability": 0.55,
                "similarity_boost": 0.80,
                "style": 0.20,
                "use_speaker_boost": True
            }
        },
        timeout=60
    )

    if not response.ok:
        raise RuntimeError(
            f"ElevenLabs API error ({response.status_code}): "
            f"{response.text[:500]}"
        )

    return response.content
