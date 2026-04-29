"""Speech provider selection helpers."""

from __future__ import annotations

from src.services.baidu_speech import get_baidu_speech_client
from src.services.qwen_speech import get_qwen_speech_client
from src.utils.config import settings


def get_speech_client():
    """Return the configured speech client implementation."""
    provider = (settings.voice.provider or "baidu").strip().lower()
    if provider == "qwen":
        return get_qwen_speech_client()
    return get_baidu_speech_client()


__all__ = ["get_speech_client"]
