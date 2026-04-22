"""Tests for the Qwen speech recognition client."""

import importlib.util
from pathlib import Path

import pytest


MODULE_PATH = Path(__file__).resolve().parents[2] / "src" / "services" / "qwen_speech.py"
MODULE_SPEC = importlib.util.spec_from_file_location("test_services_qwen_speech_module", MODULE_PATH)
qwen_speech_module = importlib.util.module_from_spec(MODULE_SPEC)
assert MODULE_SPEC.loader is not None
MODULE_SPEC.loader.exec_module(qwen_speech_module)

QwenSpeechClient = qwen_speech_module.QwenSpeechClient
get_qwen_speech_client = qwen_speech_module.get_qwen_speech_client


class DummyResponse:
    """Minimal HTTPX-like response object for tests."""

    def __init__(self, payload):
        self._payload = payload
        self.text = str(payload)

    def raise_for_status(self):
        """Pretend the response succeeded."""
        return None

    def json(self):
        """Return the canned response payload."""
        return self._payload


class DummyAsyncClient:
    """Async context manager that records outgoing HTTP requests."""

    def __init__(self, post_response=None):
        self.post_response = post_response
        self.post_calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, url, **kwargs):
        self.post_calls.append((url, kwargs))
        return self.post_response


@pytest.fixture(autouse=True)
def reset_qwen_client_singleton():
    """Reset the shared client between tests."""
    qwen_speech_module._client = None
    yield
    qwen_speech_module._client = None


def test_build_audio_data_url_uses_expected_mime_prefix():
    """The browser-recorded webm payload should become a data URL."""
    data_url = qwen_speech_module._build_audio_data_url(b"abc", "webm")

    assert data_url.startswith("data:audio/webm;base64,")


@pytest.mark.asyncio
async def test_transcribe_requires_api_key(monkeypatch):
    """Calls should fail clearly when no DashScope key is configured."""
    monkeypatch.setattr(qwen_speech_module.settings.voice, "dashscope_api_key", None)
    monkeypatch.setattr(qwen_speech_module.settings.llm, "api_key", None)
    client = QwenSpeechClient(api_key=None, model="qwen3-asr-flash", base_url="https://example.com")

    result = await client.transcribe(b"audio-bytes", format="webm", language="zh")

    assert result["success"] is False
    assert "DashScope API key is not configured" in result["error"]


@pytest.mark.asyncio
async def test_transcribe_returns_success_for_string_content(monkeypatch):
    """A string message content should be returned as the transcription text."""
    dummy_client = DummyAsyncClient(
        post_response=DummyResponse(
            {"choices": [{"message": {"content": "hello from qwen"}}]}
        )
    )
    monkeypatch.setattr(
        qwen_speech_module.httpx,
        "AsyncClient",
        lambda *args, **kwargs: dummy_client,
    )

    client = QwenSpeechClient(
        api_key="test-key",
        model="qwen3-asr-flash",
        base_url="https://dashscope.example/v1",
    )
    result = await client.transcribe(b"audio-bytes", format="webm", language="en")

    assert result == {
        "success": True,
        "text": "hello from qwen",
        "confidence": 1.0,
        "language": "en",
    }
    assert dummy_client.post_calls[0][0] == "https://dashscope.example/v1/chat/completions"
    payload = dummy_client.post_calls[0][1]["json"]
    assert payload["model"] == "qwen3-asr-flash"
    assert payload["messages"][0]["content"][0]["type"] == "input_audio"
    assert payload["asr_options"]["language"] == "en"


@pytest.mark.asyncio
async def test_transcribe_extracts_text_from_list_content(monkeypatch):
    """List-based message content should be flattened into plain text."""
    dummy_client = DummyAsyncClient(
        post_response=DummyResponse(
            {
                "choices": [
                    {
                        "message": {
                            "content": [
                                {"type": "text", "text": "line 1"},
                                {"type": "text", "text": "line 2"},
                            ]
                        }
                    }
                ]
            }
        )
    )
    monkeypatch.setattr(
        qwen_speech_module.httpx,
        "AsyncClient",
        lambda *args, **kwargs: dummy_client,
    )

    client = QwenSpeechClient(
        api_key="test-key",
        model="qwen3-asr-flash",
        base_url="https://dashscope.example/v1",
    )
    result = await client.transcribe(b"audio-bytes", format="ogg", language="zh")

    assert result["success"] is True
    assert result["text"] == "line 1\nline 2"


def test_get_qwen_speech_client_returns_singleton():
    """Repeated access should reuse the shared speech client."""
    first = get_qwen_speech_client()
    second = get_qwen_speech_client()

    assert first is second
