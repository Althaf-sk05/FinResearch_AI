"""Local Ollama LLM provider implementation (default model: llama3.2:3b)."""

from __future__ import annotations

import time

import httpx

from ai_engine.llm.base import BaseLLMProvider, LLMMessage, LLMResponse
from backend.core.exceptions import ExternalServiceError


class OllamaProvider(BaseLLMProvider):
    """Local inference via Ollama REST API without requiring any cloud API key."""

    provider_name = "ollama"

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "llama3.2:3b",
        num_ctx: int = 4096,
        timeout_seconds: int = 120,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.num_ctx = num_ctx
        self.timeout_seconds = timeout_seconds

    def is_available(self) -> tuple[bool, str]:
        """Check whether Ollama is running and whether the configured model is pulled."""
        try:
            res = httpx.get(f"{self.base_url}/api/tags", timeout=2.0)
            if res.status_code != 200:
                return False, f"Ollama responded with HTTP {res.status_code}."
            models = [m.get("name", "") for m in res.json().get("models", [])]
            if any(m == self.model or m.startswith(f"{self.model}:") for m in models):
                return True, f"Ollama ready with model '{self.model}'."
            available_str = ", ".join(models) if models else "none"
            return (
                False,
                f"Ollama is running, but model '{self.model}' is not pulled (installed: {available_str}).",
            )
        except httpx.HTTPError:
            return (
                False,
                f"Ollama server is not reachable at {self.base_url}. Start Ollama to use local mode.",
            )

    def generate(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.1,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        """Send chat messages to the local Ollama server."""
        start = time.perf_counter()
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": self.num_ctx,
                "num_predict": max_tokens,
            },
        }
        try:
            response = httpx.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=float(self.timeout_seconds),
            )
            if response.status_code == 404:
                raise ExternalServiceError(
                    f"Ollama model '{self.model}' was not found. Run `ollama pull {self.model}` "
                    "or select another model in Settings."
                )
            response.raise_for_status()
            data = response.json()
            text = (data.get("message", {}) or {}).get("content", "").strip()
            if not text:
                raise ExternalServiceError("Ollama returned an empty response.")
        except ExternalServiceError:
            raise
        except httpx.TimeoutException as exc:
            raise ExternalServiceError(
                f"Ollama timed out after {self.timeout_seconds}s while running '{self.model}'."
            ) from exc
        except httpx.HTTPError as exc:
            raise ExternalServiceError(
                f"Could not connect to local Ollama at {self.base_url}. "
                "Verify Ollama is running or switch to Gemini in Settings."
            ) from exc

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return LLMResponse(
            text=text,
            provider=self.provider_name,
            model=self.model,
            latency_ms=elapsed_ms,
        )
