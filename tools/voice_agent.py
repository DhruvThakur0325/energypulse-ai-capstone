"""Voice transcription helpers for EnergyPulse AI."""

from groq import Groq


VOICE_TRANSCRIPTION_MODEL = "whisper-large-v3-turbo"


def transcribe_audio(audio_bytes: bytes, language: str, api_key: str) -> str:
    """Transcribe a recorded WAV message using Groq's speech-recognition API."""
    if not audio_bytes:
        raise ValueError("The recorded audio is empty.")
    if not api_key.strip():
        raise ValueError("GROQ_API_KEY is required for voice transcription.")

    client = Groq(api_key=api_key)
    transcription = client.audio.transcriptions.create(
        model=VOICE_TRANSCRIPTION_MODEL,
        file=("voice-message.wav", audio_bytes, "audio/wav"),
        language=language,
        response_format="json",
    )
    text = (transcription.text or "").strip()
    if not text:
        raise ValueError("No speech was detected in the recording.")
    return text
