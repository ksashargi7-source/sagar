import os
from typing import Generator
from ..config import get_settings


def get_elevenlabs_client():
    settings = get_settings()
    api_key = settings.elevenlabs_api_key or os.getenv("ELEVENLABS_API_KEY")
    if not api_key:
        return None
    from elevenlabs import ElevenLabs
    return ElevenLabs(api_key=api_key)


def text_to_speech_stream(
    text: str,
    voice_id: str | None = None,
    model_id: str | None = None,
) -> Generator[bytes, None, None]:
    """Convert text to a speech audio stream using ElevenLabs.
    Defaults to Indian female accent (Matilda) with eleven_multilingual_v2.
    """
    settings = get_settings()
    target_voice = voice_id or settings.elevenlabs_voice_id or "XrExE9yKIg1WjnnlVkGX"
    target_model = model_id or settings.elevenlabs_model_id or "eleven_multilingual_v2"

    client = get_elevenlabs_client()
    if not client:
        raise RuntimeError("ELEVENLABS_API_KEY is not configured.")
    return client.text_to_speech.convert(
        text=text,
        voice_id=target_voice,
        model_id=target_model,
    )


def speech_to_text(audio_file, model_id: str = "scribe_v3") -> str:
    """Convert spoken audio file to text using ElevenLabs Scribe v3."""
    client = get_elevenlabs_client()
    if not client:
        raise RuntimeError("ELEVENLABS_API_KEY is not configured.")
    result = client.speech_to_text.convert(
        file=audio_file,
        model_id=model_id,
    )
    return getattr(result, "text", str(result))
