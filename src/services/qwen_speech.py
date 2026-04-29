"""Qwen speech recognition service.

This module provides speech-to-text functionality using Alibaba Cloud
DashScope's OpenAI-compatible ASR endpoint.
"""

from __future__ import annotations

import base64
import logging
import os
from typing import Any, Dict, Optional

import httpx

from src.utils.config import settings


logger = logging.getLogger(__name__)


DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"

_MIME_TYPES = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "mpeg": "audio/mpeg",
    "webm": "audio/webm",
    "ogg": "audio/ogg",
    "mp4": "audio/mp4",
    "m4a": "audio/mp4",
    "aac": "audio/aac",
    "flac": "audio/flac",
}


def _resolve_api_key(explicit_api_key: Optional[str] = None) -> Optional[str]:
    """Resolve the DashScope API key from explicit input or settings."""
    return (
        explicit_api_key
        or settings.voice.dashscope_api_key
        or os.getenv("VOICE_DASHSCOPE_API_KEY")
        or os.getenv("DASHSCOPE_API_KEY")
        or settings.llm.api_key
    )


def _resolve_base_url(explicit_base_url: Optional[str] = None) -> str:
    """Resolve the DashScope-compatible base URL."""
    return (
        explicit_base_url
        or settings.voice.qwen_asr_base_url
        or settings.llm.api_base
        or DEFAULT_BASE_URL
    ).rstrip("/")


def _build_audio_data_url(audio_data: bytes, audio_format: str) -> str:
    """Build a data URL for the uploaded audio bytes."""
    normalized_format = audio_format.lower().lstrip(".")
    mime_type = _MIME_TYPES.get(normalized_format, f"audio/{normalized_format}")
    audio_base64 = base64.b64encode(audio_data).decode("ascii")
    return f"data:{mime_type};base64,{audio_base64}"


def _extract_text_from_response(payload: Dict[str, Any]) -> str:
    """Extract transcript text from an OpenAI-compatible response payload."""
    choices = payload.get("choices") or []
    if not choices:
        return ""

    message = choices[0].get("message") or {}
    content = message.get("content", "")

    if isinstance(content, str):
        return content.strip()

    if isinstance(content, list):
        text_parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_value = item.get("text")
                if text_value:
                    text_parts.append(str(text_value))
        return "\n".join(text_parts).strip()

    return ""


class QwenSpeechClient:
    """Client for DashScope Qwen ASR."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.api_key = _resolve_api_key(api_key)
        self.model = model or settings.voice.qwen_asr_model or "qwen3-asr-flash"
        self.base_url = _resolve_base_url(base_url)

    async def transcribe(
        self,
        audio_data: bytes,
        format: str = "webm",
        rate: int = 16000,
        language: str = "zh",
    ) -> Dict[str, Any]:
        """Transcribe audio using Qwen ASR.

        Args:
            audio_data: Audio bytes from the uploaded file
            format: Audio format suffix such as webm/wav/mp3/ogg
            rate: Provided for compatibility with the existing voice interface
            language: Target language hint

        Returns:
            Normalized transcription result dictionary
        """
        del rate  # DashScope ASR infers metadata from the uploaded audio payload.

        if not self.api_key:
            return {
                "success": False,
                "error": (
                    "DashScope API key is not configured. "
                    "Set VOICE_DASHSCOPE_API_KEY or DASHSCOPE_API_KEY."
                ),
                "text": "",
                "confidence": 0.0,
            }

        if not audio_data:
            return {
                "success": False,
                "error": "Audio payload is empty.",
                "text": "",
                "confidence": 0.0,
            }

        audio_url = _build_audio_data_url(audio_data, format)
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {"data": audio_url},
                        },
                    ],
                },
            ],
            "stream": False,
            "asr_options": {
                "language": language,
                "enable_itn": False,
            },
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=60.0,
                )
                response.raise_for_status()
                result = response.json()

            text = _extract_text_from_response(result)
            if not text:
                logger.error("DashScope ASR returned an empty or unparseable response")
                return {
                    "success": False,
                    "error": "DashScope ASR returned an empty or unparseable response.",
                    "text": "",
                    "confidence": 0.0,
                }

            return {
                "success": True,
                "text": text,
                "confidence": 1.0,
                "language": language,
            }

        except httpx.HTTPStatusError as e:
            error_text = e.response.text if e.response is not None else str(e)
            logger.error("DashScope ASR HTTP status error: %s", error_text)
            return {
                "success": False,
                "error": error_text,
                "text": "",
                "confidence": 0.0,
            }
        except httpx.HTTPError as e:
            logger.error("DashScope ASR HTTP error: %s", e)
            return {
                "success": False,
                "error": f"Network error: {str(e)}",
                "text": "",
                "confidence": 0.0,
            }
        except Exception as e:
            logger.error("DashScope ASR error: %s", e)
            return {
                "success": False,
                "error": str(e),
                "text": "",
                "confidence": 0.0,
            }


_client: Optional[QwenSpeechClient] = None


def get_qwen_speech_client() -> QwenSpeechClient:
    """Get or create the shared Qwen speech client."""
    global _client
    if _client is None:
        _client = QwenSpeechClient()
    return _client


__all__ = [
    "QwenSpeechClient",
    "get_qwen_speech_client",
]
