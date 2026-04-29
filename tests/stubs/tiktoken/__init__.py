"""Minimal test-only tiktoken stub.

This lets `langchain_openai` import under constrained local environments where
the real `tiktoken` wheel cannot be installed, such as 32-bit Python on
Windows without a Rust toolchain. The current test suite only needs import-time
compatibility, not real tokenization accuracy.
"""

from __future__ import annotations


class Encoding:
    """Very small encoding shim used only by tests."""

    def __init__(self, name: str = "stub") -> None:
        self.name = name

    def encode(self, text: str) -> list[int]:
        if not isinstance(text, str):
            return []
        return [ord(char) for char in text]


def get_encoding(name: str) -> Encoding:
    """Return a deterministic stub encoding."""
    return Encoding(name)


def encoding_for_model(model_name: str) -> Encoding:
    """Return a deterministic stub encoding for a model."""
    return Encoding(model_name)


__all__ = ["Encoding", "get_encoding", "encoding_for_model"]
