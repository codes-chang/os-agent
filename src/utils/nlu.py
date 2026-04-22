"""Lightweight text-normalization helpers for intent parsing."""

from __future__ import annotations

import re
from typing import Optional


_PORT_PREFIX_PATTERN = re.compile(
    r"(?P<prefix>(?:port|端口|端口号|号端口)\s*)(?P<digits>\d(?:[\s-]*\d){1,4})",
    re.IGNORECASE,
)
_PORT_SUFFIX_PATTERN = re.compile(
    r"(?P<digits>\d(?:[\s-]*\d){1,4})(?P<suffix>\s*(?:号?端口|port))",
    re.IGNORECASE,
)


def _squash_digit_fragment(fragment: str) -> Optional[str]:
    digits = re.sub(r"\D", "", fragment or "")
    if 2 <= len(digits) <= 5:
        return digits
    return None


def normalize_port_mention(text: str) -> str:
    """Join space-split digit fragments when they clearly describe a port."""
    if not text:
        return ""

    def replace_prefix(match: re.Match[str]) -> str:
        digits = _squash_digit_fragment(match.group("digits"))
        if not digits:
            return match.group(0)
        return f"{match.group('prefix')}{digits}"

    def replace_suffix(match: re.Match[str]) -> str:
        digits = _squash_digit_fragment(match.group("digits"))
        if not digits:
            return match.group(0)
        return f"{digits}{match.group('suffix')}"

    normalized = _PORT_PREFIX_PATTERN.sub(replace_prefix, text)
    normalized = _PORT_SUFFIX_PATTERN.sub(replace_suffix, normalized)
    return normalized


def has_explicit_port_context(text: str) -> bool:
    """Return True when the text clearly names a port-related object."""
    normalized = normalize_port_mention(text)
    lowered = normalized.lower()
    return (
        "port" in lowered
        or "端口" in normalized
        or "号端口" in normalized
    )


def extract_port_reference(text: str) -> Optional[int]:
    """Extract a concrete port number from mixed English/Chinese phrasing."""
    if not text:
        return None

    normalized = normalize_port_mention(text)

    context_patterns = (
        re.compile(r"(?:port|端口|端口号|号端口)\s*(\d{2,5})", re.IGNORECASE),
        re.compile(r"(\d{2,5})\s*(?:号?端口|port)", re.IGNORECASE),
    )
    for pattern in context_patterns:
        match = pattern.search(normalized)
        if match:
            return int(match.group(1))

    generic_match = re.search(r"(?<!\d)(\d{2,5})(?!\d)", normalized)
    if generic_match:
        return int(generic_match.group(1))

    return None
