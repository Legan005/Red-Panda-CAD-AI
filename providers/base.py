"""Interfaz base y listas de modelos de respaldo para todos los proveedores de IA."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

PROVIDER_CATALOG: list[dict[str, Any]] = [
    {
        "id": "gemini",
        "name": "Google Gemini",
        "badge": "Recomendado",
        "requires_api_key": True,
        "requires_base_url": False,
        "api_key_placeholder": "AIzaSy...",
        "help_url": "https://aistudio.google.com/apikey",
        "help_text": "Obtén tu API Key gratuita o de pago en Google AI Studio. Soporta imágenes y PDFs nativos.",
    },
    {
        "id": "openai",
        "name": "OpenAI",
        "badge": "Nube",
        "requires_api_key": True,
        "requires_base_url": False,
        "api_key_placeholder": "sk-...",
        "help_url": "https://platform.openai.com/api-keys",
        "help_text": "Usa modelos GPT-4o, GPT-4.1 u o3 directamente desde tu cuenta de OpenAI.",
    },
    {
        "id": "anthropic",
        "name": "Anthropic (Claude)",
        "badge": "Nube",
        "requires_api_key": True,
        "requires_base_url": False,
        "api_key_placeholder": "sk-ant-...",
        "help_url": "https://console.anthropic.com/settings/keys",
        "help_text": "Excelente precisión escribiendo código AutoLISP y analizando planos.",
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "badge": "Multi-modelo",
        "requires_api_key": True,
        "requires_base_url": False,
        "api_key_placeholder": "sk-or-v1-...",
        "help_url": "https://openrouter.ai/keys",
        "help_text": "Accede a Gemini, Claude, GPT, DeepSeek y Qwen con una sola API Key.",
    },
    {
        "id": "local",
        "name": "Ollama / LM Studio (Local)",
        "badge": "Sin internet",
        "requires_api_key": False,
        "requires_base_url": True,
        "default_base_url": "http://localhost:11434",
        "api_key_placeholder": "Opcional (normalmente vacío)",
        "help_url": "",
        "help_text": "Ejecuta modelos en tu propia PC sin costo por token. Compatible con Ollama y LM Studio.",
    },
]

FALLBACK_MODELS: dict[str, list[str]] = {
    "gemini": [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.5-pro",
        "gemini-3-flash",
        "gemini-3-pro",
    ],
    "openai": [
        "gpt-4o",
        "gpt-4.1",
        "gpt-4.1-mini",
        "gpt-4o-mini",
        "o3-mini",
    ],
    "anthropic": [
        "claude-sonnet-4-5",
        "claude-sonnet-4-20250514",
        "claude-haiku-4-5",
        "claude-opus-4-1",
    ],
    "openrouter": [
        "google/gemini-2.5-flash",
        "google/gemini-2.5-pro",
        "anthropic/claude-sonnet-4",
        "openai/gpt-4o",
        "deepseek/deepseek-chat-v3-0324",
    ],
    "local": [
        "llama3.1",
        "qwen2.5-coder:14b",
        "qwen2.5-coder:7b",
        "gemma3:12b",
    ],
}


class AIProvider(ABC):
    """Clase base que implementan todos los proveedores de IA."""

    provider_id: str = ""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    @abstractmethod
    def list_models(self) -> tuple[list[str], bool, str]:
        """Devuelve (lista_de_modelos, es_dinamica, mensaje_estado)."""

    @abstractmethod
    def test_connection(self) -> dict[str, Any]:
        """Prueba la conexión y devuelve {'ok': bool, 'message': str, 'models': list[str]}."""

    @abstractmethod
    def generate(
        self,
        model: str,
        system_prompt: str,
        history: list[dict[str, Any]],
        user_text: str,
        cad_context_text: str,
        attachments: list[dict[str, Any]],
    ) -> dict[str, str]:
        """Envía el mensaje a la IA y devuelve {'explicacion': str, 'autolisp': str}."""
