"""Speech-to-Text helper for Streamlit audio input (honest API integration, never fabricates transcripts)."""

from __future__ import annotations

import base64
from typing import Any

import requests

from app.config import settings
from app.multilingual import LANGUAGE_META


def transcribe_audio_bytes(audio_bytes: bytes, language_code: str = "en", mime_type: str = "audio/wav") -> dict[str, Any]:
    """
    Transcribe recorded audio bytes using OpenAI Whisper or Gemini Audio API if configured.
    Never invents fake transcriptions when no speech-to-text API key is configured.
    """
    if not audio_bytes:
        return {"transcribed": False, "text": "", "provider": "none", "error": "No audio recorded."}

    if settings.OPENAI_API_KEY:
        try:
            resp = requests.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                files={"file": ("complaint.wav", audio_bytes, mime_type)},
                data={"model": "whisper-1", "language": language_code},
                timeout=20,
            )
            if resp.status_code == 200:
                text = (resp.json().get("text") or "").strip()
                return {"transcribed": True, "text": text, "provider": "openai_whisper", "error": ""}
        except Exception as exc:
            return {"transcribed": False, "text": "", "provider": "openai_whisper_error", "error": str(exc)}

    if settings.GEMINI_API_KEY:
        try:
            lang_name = next((m["name"] for m in LANGUAGE_META if m["code"] == language_code), "English")
            b64 = base64.b64encode(audio_bytes).decode("ascii")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={settings.GEMINI_API_KEY}"
            payload = {
                "contents": [{
                    "parts": [
                        {"text": f"Transcribe this student complaint audio accurately in {lang_name}. Return ONLY the transcribed text."},
                        {"inline_data": {"mime_type": mime_type, "data": b64}},
                    ]
                }]
            }
            resp = requests.post(url, json=payload, timeout=20)
            if resp.status_code == 200:
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                return {"transcribed": True, "text": text, "provider": "gemini_audio", "error": ""}
        except Exception as exc:
            return {"transcribed": False, "text": "", "provider": "gemini_audio_error", "error": str(exc)}

    return {
        "transcribed": False,
        "text": "",
        "provider": "unconfigured",
        "error": (
            "Audio recorded, but automatic speech-to-text requires OPENAI_API_KEY or GEMINI_API_KEY "
            "in .streamlit/secrets.toml (or .env). Please type or edit your complaint description below."
        ),
    }
