"""Tests for environment detection tool."""

import pytest
from unittest.mock import AsyncMock, patch

from src.tools.environment import environment_detect, environment_detect_tool


@pytest.mark.asyncio
async def test_environment_detect_tool_description():
    """Test tool has proper description."""
    assert environment_detect_tool.name == "environment_detect"
    assert "environment" in environment_detect_tool.description.lower() or "detect" in environment_detect_tool.description.lower()


@pytest.mark.asyncio
async def test_environment_detect_returns_split_display_fields():
    """Test environment detection returns display-friendly split fields."""
    outputs = {
        "cat /etc/os-release 2>/dev/null || cat /etc/issue": 'PRETTY_NAME="Ubuntu 24.04.4 LTS"\nVERSION_ID="24.04"\n',
        "uname -r": "6.6.87.2-microsoft-standard-WSL2\n",
        "uname -v": "#1 SMP PREEMPT_DYNAMIC Thu Jun 5 18:30:46 UTC 2025\n",
        "uname -m": "x86_64\n",
        "hostname": "Silqilin\n",
        "date '+%Y-%m-%d %H:%M:%S %Z'": "2026-04-21 20:15:00 CST\n",
        "uptime -p 2>/dev/null || uptime": "up 3 minutes\n",
        "lscpu | head -20": "Architecture: x86_64\n",
        "free -h": "Mem: 15Gi\n",
        "which df du ps find locate netstat ss useradd userdel 2>/dev/null; command -v systemctl; command -v apt-get; command -v yum; command -v dnf": "/usr/bin/df\n/usr/bin/du\n",
    }

    mock_pool = AsyncMock()
    mock_pool.execute = AsyncMock(
        side_effect=lambda command: {
            "success": True,
            "stdout": outputs[command],
            "stderr": "",
            "duration_ms": 10,
        }
    )

    with patch("src.tools.environment.get_ssh_pool", AsyncMock(return_value=mock_pool)):
        result = await environment_detect()

    assert result["success"] is True
    assert result["environment"]["os"]["name"] == "Ubuntu 24.04.4 LTS"
    assert result["environment"]["kernel"] == "6.6.87.2-microsoft-standard-WSL2"
    assert result["environment"]["kernel_build"] == "#1 SMP PREEMPT_DYNAMIC Thu Jun 5 18:30:46 UTC 2025"
    assert result["environment"]["architecture"] == "x86_64"
    assert result["environment"]["hostname"] == "Silqilin"
    assert result["environment"]["current_time"] == "2026-04-21 20:15:00 CST"
    assert result["environment"]["uptime"] == "up 3 minutes"
