"""Fábrica centralizada para crear proveedores de IA y consultar modelos."""

from __future__ import annotations

from typing import Any

from providers.anthropic_provider import AnthropicProvider
from providers.base import AIProvider, FALLBACK_MODELS, PROVIDER_CATALOG
from providers.gemini_provider import GeminiProvider
from providers.openai_compat import OpenAICompatProvider


def get_provider_catalog() -> list[dict[str, Any]]:
    return PROVIDER_CATALOG


def get_fallback_models(provider_id: str) -> list[str]:
    return list(FALLBACK_MODELS.get(provider_id, []))


def create_provider(provider_id: str, config: dict[str, Any]) -> AIProvider:
    if provider_id == "gemini":
        return GeminiProvider(config)
    if provider_id == "anthropic":
        return AnthropicProvider(config)
    if provider_id in ("openai", "openrouter", "local"):
        return OpenAICompatProvider(provider_id, config)
    raise ValueError(f"Proveedor de IA no soportado: {provider_id}")
