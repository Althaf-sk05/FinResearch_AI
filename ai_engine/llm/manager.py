"""Factory and health coordinator for selecting local or cloud LLM providers."""

from __future__ import annotations

from ai_engine.llm.base import BaseLLMProvider
from ai_engine.llm.gemini_provider import GeminiProvider
from ai_engine.llm.ollama_provider import OllamaProvider
from backend.core.config import Settings
from backend.core.exceptions import ValidationError


class LLMProviderManager:
    """Resolves configured LLM providers and reports safe connection diagnostics."""

    def __init__(
        self,
        env_settings: Settings,
        active_provider: str | None = None,
        ollama_model: str | None = None,
        gemini_model: str | None = None,
    ) -> None:
        self.env_settings = env_settings
        self.active_provider = (active_provider or env_settings.default_llm_provider).lower()
        self.ollama_model = ollama_model or env_settings.ollama_model
        self.gemini_model = gemini_model or env_settings.gemini_model

    def get_provider(
        self,
        provider_name: str | None = None,
        model_override: str | None = None,
    ) -> BaseLLMProvider:
        """Instantiate the requested provider ('ollama' or 'gemini')."""
        chosen = (provider_name or self.active_provider).lower()
        if chosen == "ollama":
            return OllamaProvider(
                base_url=self.env_settings.ollama_base_url,
                model=model_override or self.ollama_model,
                num_ctx=self.env_settings.ollama_num_ctx,
                timeout_seconds=self.env_settings.ollama_timeout_seconds,
            )
        if chosen == "gemini":
            secret = (
                self.env_settings.gemini_api_key.get_secret_value()
                if self.env_settings.gemini_api_key is not None
                else None
            )
            return GeminiProvider(
                api_key=secret,
                model=model_override or self.gemini_model,
            )
        raise ValidationError(f"Unsupported LLM provider '{chosen}'. Use 'ollama' or 'gemini'.")

    def get_all_statuses(self) -> dict[str, dict[str, object]]:
        """Inspect readiness of both local Ollama and optional Gemini providers."""
        ollama = self.get_provider("ollama")
        gemini = self.get_provider("gemini")
        ollama_ok, ollama_msg = ollama.is_available()
        gemini_ok, gemini_msg = gemini.is_available()
        return {
            "active_provider": self.active_provider,  # type: ignore[dict-item]
            "ollama": {
                "available": ollama_ok,
                "model": self.ollama_model,
                "message": ollama_msg,
            },
            "gemini": {
                "available": gemini_ok,
                "model": self.gemini_model,
                "message": gemini_msg,
            },
        }
