"""Compatibility helpers for optional third-party dependencies.

This project is designed to work with LangChain/LangGraph, but those
dependencies are not always available in lightweight local environments.
These helpers provide small fallbacks so the API can still start and the
UI can be exercised for manual testing.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any, Callable, Optional


try:
    from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
except ImportError:
    @dataclass
    class BaseMessage:
        """Minimal fallback message type."""

        content: str

    @dataclass
    class HumanMessage(BaseMessage):
        """Fallback human message."""

    @dataclass
    class AIMessage(BaseMessage):
        """Fallback AI message."""


try:
    from langchain_core.tools import StructuredTool
except ImportError:
    class StructuredTool:
        """Small fallback for LangChain StructuredTool.

        Only the pieces used by this project are implemented:
        - `from_function(...)`
        - `.ainvoke({...})`
        - `.name`, `.description`, `.args_schema`
        """

        def __init__(
            self,
            func: Optional[Callable[..., Any]] = None,
            coroutine: Optional[Callable[..., Any]] = None,
            name: str = "",
            description: str = "",
            args_schema: Any = None,
        ) -> None:
            self.func = func
            self.coroutine = coroutine
            self.name = name
            self.description = description
            self.args_schema = args_schema

        @classmethod
        def from_function(
            cls,
            func: Optional[Callable[..., Any]] = None,
            coroutine: Optional[Callable[..., Any]] = None,
            name: str = "",
            description: str = "",
            args_schema: Any = None,
        ) -> "StructuredTool":
            return cls(
                func=func,
                coroutine=coroutine,
                name=name,
                description=description,
                args_schema=args_schema,
            )

        async def ainvoke(self, params: Any) -> Any:
            if params is None:
                kwargs = {}
            elif hasattr(params, "model_dump"):
                kwargs = params.model_dump()
            elif isinstance(params, dict):
                kwargs = params
            else:
                kwargs = {}

            target = self.coroutine or self.func
            if target is None:
                raise RuntimeError(f"Tool '{self.name}' has no callable target")

            result = target(**kwargs)
            if inspect.isawaitable(result):
                return await result
            return result

