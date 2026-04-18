"""Tests for disk monitoring tool."""

import pytest

from src.tools.disk import disk_monitor_tool, parse_df_output, DiskUsageInfo


@pytest.mark.asyncio
async def test_disk_monitor_tool_description():
    """Test that tool has proper description."""
    assert disk_monitor_tool.name == "disk_monitor"
    assert "disk usage" in disk_monitor_tool.description.lower()


def test_parse_df_output():
    """Test parsing df -h output."""
    output = """Filesystem      Size  Used Avail Use% Mounted on
/dev/sda1        50G   22G   26G  46% /
/dev/sda2       100G   50G   50G  50% /home"""
    result = parse_df_output(output)
    assert len(result) == 2
    assert result[0].mount_point == "/"
    assert result[0].percent_used == 46
    assert result[1].mount_point == "/home"


def test_parse_df_output_single():
    """Test parsing single filesystem."""
    output = """Filesystem      Size  Used Avail Use% Mounted on
/dev/sda1        50G   23G   27G  46% /"""
    result = parse_df_output(output)
    assert len(result) == 1
    assert result[0].total_gb == 50
    assert result[0].used_gb == 23


def test_parse_df_output_empty():
    """Test parsing empty output."""
    result = parse_df_output("")
    assert len(result) == 0


def test_parse_df_output_with_megabytes():
    """Test parsing output with MB sizes."""
    output = """Filesystem      Size  Used Avail Use% Mounted on
/dev/sda1       500M  100M  400M  20% /boot"""
    result = parse_df_output(output)
    assert len(result) == 1
    assert result[0].total_gb == pytest.approx(500 / 1024, rel=0.01)
    assert result[0].used_gb == pytest.approx(100 / 1024, rel=0.01)


def test_disk_usage_info_to_dict():
    """Test DiskUsageInfo to_dict method."""
    info = DiskUsageInfo(
        filesystem="/dev/sda1",
        total_gb=50.0,
        used_gb=22.0,
        avail_gb=26.0,
        percent_used=46,
        mount_point="/",
    )
    result = info.to_dict()
    assert result["filesystem"] == "/dev/sda1"
    assert result["total_gb"] == 50.0
    assert result["used_gb"] == 22.0
    assert result["avail_gb"] == 26.0
    assert result["percent_used"] == 46
    assert result["mount_point"] == "/"


def test_disk_usage_info_repr():
    """Test DiskUsageInfo repr method."""
    info = DiskUsageInfo(
        filesystem="/dev/sda1",
        total_gb=50.0,
        used_gb=22.0,
        avail_gb=26.0,
        percent_used=46,
        mount_point="/",
    )
    repr_str = repr(info)
    assert "DiskUsageInfo" in repr_str
    assert "/" in repr_str
    assert "22.0GB" in repr_str
    assert "50.0GB" in repr_str
    assert "46%" in repr_str
