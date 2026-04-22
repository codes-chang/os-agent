"""Tests for the Baidu speech recognition client."""

import importlib.util
import time
from pathlib import Path
from unittest.mock import AsyncMock

import pytest


MODULE_PATH = Path(__file__).resolve().parents[2] / "src" / "services" / "baidu_speech.py"
MODULE_SPEC = importlib.util.spec_from_file_location("test_services_baidu_speech_module", MODULE_PATH)
baidu_speech_module = importlib.util.module_from_spec(MODULE_SPEC)
assert MODULE_SPEC.loader is not None
MODULE_SPEC.loader.exec_module(baidu_speech_module)

BaiduSpeechClient = baidu_speech_module.BaiduSpeechClient
get_baidu_speech_client = baidu_speech_module.get_baidu_speech_client


class DummyResponse:
    """Minimal HTTPX-like response object for tests."""

    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        """Pretend the response is successful."""
        return None

    def json(self):
        """Return the canned response payload."""
        return self._payload


class DummyAsyncClient:
    """Async context manager that records outgoing HTTP requests."""

    def __init__(self, get_response=None, post_response=None):
        self.get_response = get_response
        self.post_response = post_response
        self.get_calls = []
        self.post_calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, url, **kwargs):
        self.get_calls.append((url, kwargs))
        return self.get_response

    async def post(self, url, **kwargs):
        self.post_calls.append((url, kwargs))
        return self.post_response


@pytest.fixture(autouse=True)
def reset_baidu_client_singleton():
    """Reset the shared client between tests."""
    baidu_speech_module._client = None
    baidu_speech_module._FFMPEG_PATH = None
    yield
    baidu_speech_module._client = None
    baidu_speech_module._FFMPEG_PATH = None


@pytest.fixture
def valid_wav_bytes():
    """Return a tiny byte sequence with a valid WAV header."""
    return b"RIFF" + b"\x24\x00\x00\x00" + b"WAVE" + (b"\x00" * 32)


@pytest.mark.asyncio
async def test_get_access_token_uses_cached_token_without_http_call(monkeypatch):
    """A still-valid cached token should be returned directly."""
    dummy_client = DummyAsyncClient(
        get_response=DummyResponse({"access_token": "new-token", "expires_in": 600})
    )
    monkeypatch.setattr(
        baidu_speech_module.httpx,
        "AsyncClient",
        lambda *args, **kwargs: dummy_client,
    )

    client = BaiduSpeechClient(api_key="api-key", secret_key="secret-key")
    client._access_token = "cached-token"
    client._token_expires_at = time.time() + 3600

    token = await client._get_access_token()

    assert token == "cached-token"
    assert dummy_client.get_calls == []


@pytest.mark.asyncio
async def test_get_access_token_fetches_and_caches_new_token(monkeypatch):
    """Expired tokens should be refreshed through the OAuth endpoint."""
    dummy_client = DummyAsyncClient(
        get_response=DummyResponse({"access_token": "fresh-token", "expires_in": 1200})
    )
    monkeypatch.setattr(
        baidu_speech_module.httpx,
        "AsyncClient",
        lambda *args, **kwargs: dummy_client,
    )

    client = BaiduSpeechClient(api_key="api-key", secret_key="secret-key")

    token = await client._get_access_token()

    assert token == "fresh-token"
    assert client._access_token == "fresh-token"
    assert client._token_expires_at > time.time()
    assert dummy_client.get_calls[0][1]["params"]["client_id"] == "api-key"


@pytest.mark.asyncio
async def test_transcribe_returns_error_when_ffmpeg_missing_for_unsupported_format(monkeypatch):
    """Unsupported formats should fail fast when ffmpeg is unavailable."""
    client = BaiduSpeechClient(api_key="api-key", secret_key="secret-key")
    monkeypatch.setattr(client, "_get_access_token", AsyncMock(return_value="token"))
    monkeypatch.setattr(baidu_speech_module, "_check_ffmpeg_available", lambda: False)

    result = await client.transcribe(b"webm-bytes", format="webm", language="en")

    assert result["success"] is False
    assert "ffmpeg is not available" in result["error"]


@pytest.mark.asyncio
async def test_transcribe_returns_error_when_conversion_fails(monkeypatch):
    """Conversion failures should surface a clear error to callers."""
    client = BaiduSpeechClient(api_key="api-key", secret_key="secret-key")
    monkeypatch.setattr(client, "_get_access_token", AsyncMock(return_value="token"))
    monkeypatch.setattr(baidu_speech_module, "_check_ffmpeg_available", lambda: True)
    monkeypatch.setattr(baidu_speech_module, "_convert_audio_format", lambda **kwargs: None)

    result = await client.transcribe(b"webm-bytes", format="webm", language="zh")

    assert result["success"] is False
    assert "Failed to convert audio" in result["error"]


@pytest.mark.asyncio
async def test_transcribe_rejects_invalid_wav_header(monkeypatch):
    """Malformed WAV payloads should be rejected before hitting the network."""
    client = BaiduSpeechClient(api_key="api-key", secret_key="secret-key")
    monkeypatch.setattr(client, "_get_access_token", AsyncMock(return_value="token"))

    invalid_wav = b"NOPE" + b"\x00\x00\x00\x00" + b"FAIL" + (b"\x00" * 32)
    result = await client.transcribe(invalid_wav, format="wav", language="en")

    assert result["success"] is False
    assert result["error"] == "WAV file header is invalid"


@pytest.mark.asyncio
async def test_transcribe_returns_successful_response(monkeypatch, valid_wav_bytes):
    """Successful Baidu responses should be normalized into the public result shape."""
    dummy_client = DummyAsyncClient(
        post_response=DummyResponse({"err_no": 0, "result": ["hello", "world"]})
    )
    monkeypatch.setattr(client := BaiduSpeechClient("api-key", "secret-key"), "_get_access_token", AsyncMock(return_value="token"))
    monkeypatch.setattr(
        baidu_speech_module.httpx,
        "AsyncClient",
        lambda *args, **kwargs: dummy_client,
    )

    result = await client.transcribe(valid_wav_bytes, format="wav", language="en")

    assert result == {
        "success": True,
        "text": "hello world",
        "confidence": 0.95,
        "language": "en",
    }
    assert dummy_client.post_calls[0][1]["json"]["dev_pid"] == 1737


@pytest.mark.asyncio
async def test_transcribe_returns_baidu_api_error(monkeypatch, valid_wav_bytes):
    """Baidu API errors should be returned as structured failures."""
    dummy_client = DummyAsyncClient(
        post_response=DummyResponse({"err_no": 3301, "err_msg": "audio quality error"})
    )
    monkeypatch.setattr(client := BaiduSpeechClient("api-key", "secret-key"), "_get_access_token", AsyncMock(return_value="token"))
    monkeypatch.setattr(
        baidu_speech_module.httpx,
        "AsyncClient",
        lambda *args, **kwargs: dummy_client,
    )

    result = await client.transcribe(valid_wav_bytes, format="wav", language="zh")

    assert result["success"] is False
    assert result["error"] == "audio quality error"
    assert result["text"] == ""
    assert result["confidence"] == 0.0


def test_get_baidu_speech_client_returns_singleton():
    """Repeated access should reuse the shared speech client."""
    first = get_baidu_speech_client()
    second = get_baidu_speech_client()

    assert first is second
