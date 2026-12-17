"""Gestión de configuración local almacenada en %APPDATA%\\AutoCAD_AI_Assistant\\config.json."""

from __future__ import annotations

import copy
import ctypes
import json
import locale
import os
import tempfile
import threading
from typing import Any

from core.paths import get_config_path


def detect_system_language() -> str:
    """Detecta si Windows está en español ('es') o inglés ('en') para elegir el idioma inicial."""
    try:
        lang_id = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        primary = lang_id & 0x3FF
        if primary == 0x0A:  # LANG_SPANISH
            return "es"
        return "en"
    except Exception:
        pass
    try:
        loc = str(locale.getlocale()[0] or "").lower()
        return "es" if loc.startswith("es") else "en"
    except Exception:
        return "es"


DEFAULT_CONFIG: dict[str, Any] = {
    "configured": False,
    "language": "",  # "" = autodetectar Windows | "es" | "en"
    "active_tab": "welcome",  # "welcome", "agy", "codex", "claude", "opencode", "chat_api"
    "cli_permissions": "auto",  # "auto" (Todo sin preguntar) | "ask" (Preguntar antes)
    "active_provider": "gemini",
    "always_on_top": True,
    "pin_mode": "auto",  # "auto" (solo sobre AutoCAD), "always" (siempre), "off" (normal)
    "preview_mode": False,
    "agent_verify_mode": True,  # Ciclo agente con auto-verificación visual
    "providers": {
        "gemini": {
            "api_key": "",
            "model": "gemini-3.5-flash-lite",
            "models_cache": [],
        },
        "openai": {
            "api_key": "",
            "model": "gpt-4o",
            "models_cache": [],
        },
        "anthropic": {
            "api_key": "",
            "model": "claude-sonnet-4-20250514",
            "models_cache": [],
        },
        "openrouter": {
            "api_key": "",
            "model": "google/gemini-2.5-flash",
            "models_cache": [],
        },
        "local": {
            "base_url": "http://localhost:11434",
            "api_key": "",
            "model": "llama3.1",
            "models_cache": [],
        },
    },
}


def _deep_merge(defaults: dict[str, Any], loaded: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(defaults)
    for key, value in loaded.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


class ConfigManager:
    """Carga y guarda la configuración de forma segura, atómica y thread-safe fuera del código fuente."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._path = get_config_path()
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if not self._path.exists():
            return copy.deepcopy(DEFAULT_CONFIG)
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return _deep_merge(DEFAULT_CONFIG, raw)
        except Exception:
            pass
        return copy.deepcopy(DEFAULT_CONFIG)

    def save(self) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self._data, indent=2, ensure_ascii=False)
            fd, tmp_name = tempfile.mkstemp(prefix=".cfg_", suffix=".tmp", dir=str(self._path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fp:
                    fp.write(payload)
                    fp.flush()
                    os.fsync(fp.fileno())
                os.replace(tmp_name, self._path)
            except Exception:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise

    def get_all(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def get_active_provider(self) -> str:
        with self._lock:
            return str(self._data.get("active_provider", "gemini"))

    def get_provider_config(self, provider_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            pid = provider_id or str(self._data.get("active_provider", "gemini"))
            providers = self._data.get("providers", {})
            return copy.deepcopy(providers.get(pid, {}))

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._data = _deep_merge(self._data, patch)
            self.save()
            return copy.deepcopy(self._data)

    def set_provider_model(self, provider_id: str, model: str) -> None:
        with self._lock:
            if provider_id in self._data["providers"]:
                self._data["providers"][provider_id]["model"] = model
                self.save()

    def set_provider_models_cache(self, provider_id: str, models: list[str]) -> None:
        with self._lock:
            if provider_id in self._data["providers"]:
                self._data["providers"][provider_id]["models_cache"] = models
                self.save()
