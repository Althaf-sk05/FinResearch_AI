"""Abstract base classes and types for hybrid LLM providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal


@dataclass(slots=True)
class LLMMessage:
    """Single chat message passed to an LLM provider."""

    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(slots=True)
class LLMResponse:
    """Standardized response returned by any LLM provider."""

    text: str
    provider: str
    model: str
    latency_ms: int


class BaseLLMProvider(ABC):
    """Abstract interface enabling seamless switching between local and cloud models."""

    provider_name: str

    @abstractmethod
    def is_available(self) -> tuple[bool, str]:
        """Return (is_ready, human_readable_status_message)."""

    @abstractmethod
    def generate(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.1,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        """Generate a completion from a list of structured messages."""
