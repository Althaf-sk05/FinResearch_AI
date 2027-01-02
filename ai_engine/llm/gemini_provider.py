"""Optional Google Gemini cloud LLM provider implementation."""

from __future__ import annotations

import logging
import time

from ai_engine.llm.base import BaseLLMProvider, LLMMessage, LLMResponse
from backend.core.exceptions import ExternalServiceError

logger = logging.getLogger(__name__)


class GeminiProvider(BaseLLMProvider):
    """Cloud inference via the official google-genai SDK when GEMINI_API_KEY is set."""

    provider_name = "gemini"

    def __init__(self, api_key: str | None, model: str = "gemini-3.5-flash-lite") -> None:
        self._api_key = (api_key or "").strip()
        self.model = model

    def is_available(self) -> tuple[bool, str]:
        """Verify that a Gemini API key is configured without making a billable call."""
        if not self._api_key:
            return (
                False,
                "GEMINI_API_KEY is not configured in .env. Local Ollama mode works without it.",
            )
        return True, f"Gemini API key configured for model '{self.model}'."

    def generate(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.1,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        """Generate a response using Gemini while keeping API keys strictly hidden."""
        if not self._api_key:
            raise ExternalServiceError(
                "Gemini provider selected, but GEMINI_API_KEY is not set in .env."
            )

        start = time.perf_counter()
        system_parts = [m.content for m in messages if m.role == "system"]
        conversation_parts = [
            f"{m.role.upper()}: {m.content}" for m in messages if m.role != "system"
        ]
        prompt_text = "\n\n".join(conversation_parts)

        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self._api_key)
            config = types.GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                system_instruction="\n\n".join(system_parts) if system_parts else None,
            )
            response = client.models.generate_content(
                model=self.model,
                contents=prompt_text,
                config=config,
            )
            text = (getattr(response, "text", None) or "").strip()
            if not text:
                raise ExternalServiceError("Gemini returned an empty response.")
        except ExternalServiceError:
            raise
        except Exception as exc:
            # Keep detailed provider errors in server logs only; never return raw SDK
            # messages to clients because they may contain request metadata.
            logger.exception(
                "Gemini request failed (model=%s, exception_type=%s)",
                self.model,
                type(exc).__name__,
            )
            status_code = getattr(exc, "status_code", None)
            if status_code is None:
                status_code = getattr(getattr(exc, "response", None), "status_code", None)

            if status_code == 401:
                hint = "Google rejected the API credentials. Verify GEMINI_API_KEY in Render."
            elif status_code == 403:
                hint = "Google denied access. Check API restrictions and project permissions."
            elif status_code == 404:
                hint = f"Google could not find model '{self.model}'. Check the configured Gemini model name."
            elif status_code == 429:
                hint = "Gemini rate limit or quota exceeded. Check Google AI Studio usage and billing limits."
            elif status_code is not None and status_code >= 500:
                hint = "Google's Gemini service returned a server error. Retry shortly."
            else:
                hint = "Check the Render backend logs for the detailed provider error and verify Gemini configuration."
            raise ExternalServiceError(
                f"Gemini API request failed for model '{self.model}'. {hint}"
            ) from exc

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return LLMResponse(
            text=text,
            provider=self.provider_name,
            model=self.model,
            latency_ms=elapsed_ms,
        )
