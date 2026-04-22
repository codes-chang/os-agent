"""Baidu Speech Recognition service.

This module provides speech-to-text functionality using Baidu's AI Cloud API.
"""

import base64
import glob
import json
import logging
import os
import subprocess
import tempfile
import time
from typing import Optional, Dict, Any
import httpx
from pathlib import Path

from src.utils.config import settings


logger = logging.getLogger(__name__)


# Baidu API endpoints
BAIDU_OAUTH_URL = "https://aip.baidubce.com/oauth/2.0/token"
BAIDU_ASR_URL = "https://vop.baidu.com/server_api"


# Baidu supported formats
BAIDU_SUPPORTED_FORMATS = {"wav", "pcm", "mp3", "opus"}

# Store the full path to ffmpeg if found in non-standard location
_FFMPEG_PATH: Optional[str] = None


def _get_ffmpeg_command() -> str:
    """Get the ffmpeg command, trying full path if needed."""
    global _FFMPEG_PATH
    if _FFMPEG_PATH and os.path.exists(_FFMPEG_PATH):
        return _FFMPEG_PATH

    # Try a repo-local portable ffmpeg build first.
    try:
        repo_root = Path(__file__).resolve().parents[2]
        matches = list(repo_root.glob("tools/ffmpeg/**/ffmpeg.exe"))
        if matches:
            _FFMPEG_PATH = str(matches[0])
            return _FFMPEG_PATH
    except Exception:
        pass

    # Try to find in WinGet location
    try:
        localappdata = os.environ.get('LOCALAPPDATA', '')
        if localappdata:
            pattern = os.path.join(
                localappdata,
                r"Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe",
                "ffmpeg-*",
                "bin",
                "ffmpeg.exe"
            )
            matches = glob.glob(pattern)
            if matches:
                _FFMPEG_PATH = matches[0]
                return _FFMPEG_PATH
    except Exception:
        pass

    return "ffmpeg"


def _check_ffmpeg_available() -> bool:
    """Check if ffmpeg is available on the system."""
    try:
        ffmpeg_cmd = _get_ffmpeg_command()
        subprocess.run(
            [ffmpeg_cmd, "-version"],
            capture_output=True,
            check=True,
            timeout=5,
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _convert_audio_format(
    audio_data: bytes,
    input_format: str,
    output_format: str = "wav",
    sample_rate: int = 16000,
) -> Optional[bytes]:
    """Convert audio format using ffmpeg.

    Args:
        audio_data: Input audio data as bytes
        input_format: Input audio format (webm, ogg, m4a, etc.)
        output_format: Output audio format (wav, mp3, etc.)
        sample_rate: Target sample rate in Hz

    Returns:
        Converted audio data as bytes, or None if conversion fails
    """
    try:
        # Write input to temp file
        with tempfile.NamedTemporaryFile(
            suffix=f".{input_format}",
            delete=False,
        ) as input_file:
            input_path = input_file.name
            input_file.write(audio_data)

        logger.debug(f"Converting audio: {len(audio_data)} bytes, {input_format} -> {output_format} @ {sample_rate}Hz")

        # Create temp output path
        output_path = input_path.replace(f".{input_format}", f".{output_format}")

        try:
            # Run ffmpeg conversion
            ffmpeg_cmd = _get_ffmpeg_command()

            # Use higher quality settings
            subprocess.run(
                [
                    ffmpeg_cmd,
                    "-y",
                    "-i", input_path,
                    "-ar", str(sample_rate),  # Sample rate
                    "-ac", "1",                # Mono
                    "-sample_fmt", "s16",      # 16-bit PCM
                    "-loglevel", "error",
                    output_path,
                ],
                capture_output=True,
                check=True,
                timeout=30,
            )

            # Read converted output
            with open(output_path, "rb") as f:
                converted_data = f.read()

            logger.debug(f"Successfully converted audio from {input_format} to {output_format}: {len(converted_data)} bytes")
            return converted_data

        finally:
            # Clean up temp files
            if os.path.exists(input_path):
                os.unlink(input_path)
            if os.path.exists(output_path):
                os.unlink(output_path)

    except subprocess.CalledProcessError as e:
        error_msg = e.stderr.decode() if e.stderr else str(e)
        logger.error(f"ffmpeg conversion failed: {error_msg}")
        logger.error(f"stdout: {e.stdout.decode() if e.stdout else 'empty'}")
        return None
    except Exception as e:
        logger.error(f"Audio conversion error: {e}")
        return None


class BaiduSpeechClient:
    """Client for Baidu Speech Recognition API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        secret_key: Optional[str] = None,
    ):
        """Initialize Baidu Speech client.

        Args:
            api_key: Baidu API Key (defaults to settings)
            secret_key: Baidu Secret Key (defaults to settings)
        """
        self.api_key = api_key or settings.voice.baiduspeechapikey
        self.secret_key = secret_key or settings.voice.baiduspeechsecretkey
        self._access_token: Optional[str] = None
        self._token_expires_at: float = 0

    async def _get_access_token(self) -> str:
        """Get or refresh access token.

        Returns:
            Access token string
        """
        # Check if token is still valid (with 5 min buffer)
        if self._access_token and time.time() < self._token_expires_at - 300:
            return self._access_token

        # Fetch new token
        params = {
            "grant_type": "client_credentials",
            "client_id": self.api_key,
            "client_secret": self.secret_key,
        }

        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(BAIDU_OAUTH_URL, params=params, timeout=10.0)
                response.raise_for_status()
                data = response.json()

                self._access_token = data.get("access_token")
                expires_in = data.get("expires_in", 2592000)  # Default 30 days
                self._token_expires_at = time.time() + expires_in

                logger.info("Successfully obtained Baidu access token")
                return self._access_token

            except httpx.HTTPError as e:
                logger.error(f"Failed to get Baidu access token: {e}")
                raise

    async def transcribe(
        self,
        audio_data: bytes,
        format: str = "wav",
        rate: int = 16000,
        language: str = "zh",
    ) -> Dict[str, Any]:
        """Transcribe audio to text using Baidu Speech Recognition.

        Args:
            audio_data: Audio data as bytes
            format: Audio format (mp3, wav, pcm, opus, webm, ogg, m4a)
            rate: Sample rate in Hz
            language: Language code (zh, en, etc.)

        Returns:
            Dictionary containing:
                - success: Whether transcription succeeded
                - text: Transcribed text
                - confidence: Confidence score (0-1)
                - error: Error message if failed
        """
        try:
            access_token = await self._get_access_token()

            # Convert unsupported formats to wav
            if format.lower() not in BAIDU_SUPPORTED_FORMATS:
                logger.debug(f"Converting audio from {format} to wav for Baidu API")

                if not _check_ffmpeg_available():
                    return {
                        "success": False,
                        "error": (
                            f"Audio format {format} is not supported by Baidu API. "
                            f"ffmpeg is not available. Please install ffmpeg."
                        ),
                        "text": "",
                        "confidence": 0.0,
                    }

                converted_audio = _convert_audio_format(
                    audio_data=audio_data,
                    input_format=format.lower(),
                    output_format="wav",
                    sample_rate=16000,  # Always use 16kHz for Baidu
                )
                if converted_audio is None:
                    return {
                        "success": False,
                        "error": (
                            f"Failed to convert audio from {format} to wav using ffmpeg. "
                            f"Please check if the audio data is valid."
                        ),
                        "text": "",
                        "confidence": 0.0,
                    }
                audio_data = converted_audio
                format = "wav"
                rate = 16000  # Update rate to match the converted audio

            baidu_format = format.lower()

            # Validate WAV file format
            if baidu_format == "wav":
                if len(audio_data) < 44:
                    logger.error(f"WAV file too small: {len(audio_data)} bytes")
                    return {
                        "success": False,
                        "error": "WAV file header is invalid (too small)",
                        "text": "",
                        "confidence": 0.0,
                    }
                # Check RIFF header
                if audio_data[:4] != b'RIFF' or audio_data[8:12] != b'WAVE':
                    logger.error(f"Invalid WAV header: {audio_data[:12].hex()}")
                    return {
                        "success": False,
                        "error": "WAV file header is invalid",
                        "text": "",
                        "confidence": 0.0,
                    }
                logger.debug(f"Valid WAV header detected, size: {len(audio_data)} bytes")

            # Language parameter mapping
            dev_pid = {
                "zh": 1537,  # Mandarin (default)
                "en": 1737,  # English
                "yue": 1637,  # Cantonese
                "sichuan": 1738,  # Sichuan
            }

            # Prepare request
            audio_base64 = base64.b64encode(audio_data).decode('utf-8')

            payload = {
                "format": baidu_format,
                "rate": rate,
                "channel": 1,
                "cuid": "os_agent_client",
                "token": access_token,
                "speech": audio_base64,
                "len": len(audio_data),
            }

            if language in dev_pid:
                payload["dev_pid"] = dev_pid[language]

            logger.info(f"Sending to Baidu: format={baidu_format}, rate={rate}, audio_len={len(audio_data)}, dev_pid={payload.get('dev_pid', 1537)}")

            async with httpx.AsyncClient() as client:
                response = await client.post(
                    BAIDU_ASR_URL,
                    json=payload,
                    headers={"Content-Type": "application/json"},
                    timeout=30.0,
                )
                response.raise_for_status()
                result = response.json()

            logger.debug(f"Baidu response: err_no={result.get('err_no')}, err_msg={result.get('err_msg')}, result={result.get('result')}")

            # Parse response
            if result.get("err_no") == 0:
                result_text = result.get("result", [])
                text = " ".join(result_text) if result_text else ""

                confidence = 0.95

                return {
                    "success": True,
                    "text": text,
                    "confidence": confidence,
                    "language": language,
                }
            else:
                error_msg = result.get("err_msg", f"Error code: {result.get('err_no')}")
                logger.error(f"Baidu ASR error: {error_msg}")
                return {
                    "success": False,
                    "error": error_msg,
                    "text": "",
                    "confidence": 0.0,
                }

        except httpx.HTTPError as e:
            logger.error(f"Baidu ASR HTTP error: {e}")
            return {
                "success": False,
                "error": f"Network error: {str(e)}",
                "text": "",
                "confidence": 0.0,
            }
        except Exception as e:
            logger.error(f"Baidu ASR error: {e}")
            return {
                "success": False,
                "error": str(e),
                "text": "",
                "confidence": 0.0,
            }


# Global client instance
_client: Optional[BaiduSpeechClient] = None


def get_baidu_speech_client() -> BaiduSpeechClient:
    """Get or create the global Baidu Speech client.

    Returns:
        The shared BaiduSpeechClient instance
    """
    global _client
    if _client is None:
        _client = BaiduSpeechClient()
    return _client


__all__ = [
    "BaiduSpeechClient",
    "get_baidu_speech_client",
]
