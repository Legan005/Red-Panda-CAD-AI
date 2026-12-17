"""Proveedores compatibles con la API de OpenAI: OpenAI, OpenRouter y Ollama/LM Studio (local)."""

from __future__ import annotations

from typing import Any

import httpx
from openai import OpenAI

from core.prompts import build_attachments_text_block, parse_ai_response
from providers.base import AIProvider, FALLBACK_MODELS


class OpenAICompatProvider(AIProvider):
    """Gestiona OpenAI, OpenRouter y servidores locales (Ollama / LM Studio)."""

    def __init__(self, provider_id: str, config: dict[str, Any]) -> None:
        super().__init__(config)
        self.provider_id = provider_id

    def _resolve_base_url(self) -> str | None:
        if self.provider_id == "openai":
            return None
        if self.provider_id == "openrouter":
            return "https://openrouter.ai/api/v1"
        # Local (Ollama / LM Studio)
        raw = (self.config.get("base_url") or "http://localhost:11434").strip().rstrip("/")
        if raw.endswith("/v1"):
            return raw
        return f"{raw}/v1"

    def _resolve_api_key(self) -> str:
        key = (self.config.get("api_key") or "").strip()
        if self.provider_id in ("openai", "openrouter") and not key:
            label = "OpenAI" if self.provider_id == "openai" else "OpenRouter"
            raise ValueError(f"Falta la API Key de {label}.")
        return key or "local-no-key"

    def _client(self) -> OpenAI:
        kwargs: dict[str, Any] = {
            "api_key": self._resolve_api_key(),
            "timeout": 150.0,
        }
        base_url = self._resolve_base_url()
        if base_url:
            kwargs["base_url"] = base_url
        if self.provider_id == "openrouter":
            kwargs["default_headers"] = {
                "HTTP-Referer": "https://redpanda-cad-ai.local",
                "X-Title": "Red Panda CAD AI Assistant",
            }
        return OpenAI(**kwargs)

    def _list_local_models(self) -> tuple[list[str], bool, str]:
        raw_base = (self.config.get("base_url") or "http://localhost:11434").strip().rstrip("/")
        root_base = raw_base[:-3] if raw_base.endswith("/v1") else raw_base

        # 1) Intentar endpoint nativo de Ollama (/api/tags)
        try:
            with httpx.Client(timeout=5.0) as http:
                resp = http.get(f"{root_base}/api/tags")
                if resp.status_code == 200:
                    data = resp.json()
                    models = [m["name"] for m in data.get("models", []) if m.get("name")]
                    if models:
                        return models, True, f"{len(models)} modelo(s) detectado(s) en Ollama."
                    return (
                        FALLBACK_MODELS["local"],
                        True,
                        "Ollama responde, pero aún no tiene modelos descargados (usa 'ollama pull ...').",
                    )
        except Exception:
            pass

        # 2) Intentar endpoint OpenAI-compatible (/v1/models - LM Studio u Ollama /v1)
        try:
            headers = {}
            api_key = (self.config.get("api_key") or "").strip()
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            with httpx.Client(timeout=5.0) as http:
                resp = http.get(f"{root_base}/v1/models", headers=headers)
                resp.raise_for_status()
                data = resp.json()
                models = [m["id"] for m in data.get("data", []) if m.get("id")]
                if models:
                    return models, True, f"{len(models)} modelo(s) detectado(s) en el servidor local."
                return (
                    FALLBACK_MODELS["local"],
                    True,
                    "Servidor local activo, pero no reportó modelos cargados.",
                )
        except Exception as exc:
            return (
                FALLBACK_MODELS["local"],
                False,
                f"No se pudo conectar al servidor local en {raw_base} ({exc}).",
            )

    def _list_openrouter_models(self) -> tuple[list[str], bool, str]:
        try:
            api_key = self._resolve_api_key()
            headers = {"Authorization": f"Bearer {api_key}"}
            with httpx.Client(timeout=12.0) as http:
                resp = http.get("https://openrouter.ai/api/v1/models", headers=headers)
                resp.raise_for_status()
                data = resp.json()
                all_ids = [m["id"] for m in data.get("data", []) if m.get("id")]

            if not all_ids:
                return FALLBACK_MODELS["openrouter"], False, "Usando lista de respaldo."

            # Poner primero los modelos más útiles para arquitectura/código y luego el resto
            priority = FALLBACK_MODELS["openrouter"]
            prioritized = [m for m in priority if m in all_ids]
            others = [m for m in all_ids if m not in prioritized]
            combined = prioritized + others[:120]
            return combined, True, f"{len(all_ids)} modelos disponibles en OpenRouter."
        except Exception as exc:
            return (
                FALLBACK_MODELS["openrouter"],
                False,
                f"No se pudo consultar OpenRouter ({exc}). Usando lista de respaldo.",
            )

    def _list_openai_models(self) -> tuple[list[str], bool, str]:
        try:
            client = self._client()
            resp = client.models.list()
            models: list[str] = []
            for m in resp.data:
                mid = m.id
                lower = mid.lower()
                if any(
                    lower.startswith(prefix)
                    for prefix in ("gpt-4", "gpt-5", "o1", "o3", "o4", "chatgpt-")
                ) and not any(
                    skip in lower
                    for skip in ("audio", "realtime", "transcribe", "tts", "image", "search", "instruct")
                ):
                    models.append(mid)

            if not models:
                return FALLBACK_MODELS["openai"], False, "Usando lista de respaldo de OpenAI."

            # Priorizar los recomendados arriba
            priority = FALLBACK_MODELS["openai"]
            prioritized = [m for m in priority if m in models]
            others = sorted(m for m in set(models) if m not in prioritized)
            return prioritized + others, True, f"{len(models)} modelos cargados desde OpenAI."
        except Exception as exc:
            return (
                FALLBACK_MODELS["openai"],
                False,
                f"No se pudo consultar OpenAI ({exc}). Usando lista de respaldo.",
            )

    def list_models(self) -> tuple[list[str], bool, str]:
        if self.provider_id == "local":
            return self._list_local_models()
        if self.provider_id == "openrouter":
            return self._list_openrouter_models()
        return self._list_openai_models()

    def test_connection(self) -> dict[str, Any]:
        models, is_live, msg = self.list_models()
        if self.provider_id == "openrouter" and is_live:
            # Verificar que la API Key de OpenRouter sea realmente válida consultando /auth/key
            try:
                api_key = self._resolve_api_key()
                with httpx.Client(timeout=8.0) as http:
                    r = http.get(
                        "https://openrouter.ai/api/v1/auth/key",
                        headers={"Authorization": f"Bearer {api_key}"},
                    )
                    if r.status_code != 200:
                        return {
                            "ok": False,
                            "message": f"La API Key de OpenRouter no pasó la validación ({r.status_code}). Revísala.",
                            "models": FALLBACK_MODELS["openrouter"],
                        }
            except Exception as auth_exc:
                return {
                    "ok": False,
                    "message": f"No se pudo validar tu API Key de OpenRouter: {auth_exc}",
                    "models": FALLBACK_MODELS["openrouter"],
                }

        return {
            "ok": is_live,
            "message": f"Conexión exitosa. {msg}" if is_live else msg,
            "models": models,
        }

    def generate(
        self,
        model: str,
        system_prompt: str,
        history: list[dict[str, Any]],
        user_text: str,
        cad_context_text: str,
        attachments: list[dict[str, Any]],
    ) -> dict[str, str]:
        client = self._client()
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]

        for msg in history[-14:]:
            role = "assistant" if msg.get("role") == "assistant" else "user"
            content = msg.get("content", "")
            if role == "assistant" and msg.get("autolisp"):
                content = f"{content}\n\n[AutoLISP generado previamente]:\n{msg['autolisp']}"
            if content.strip():
                messages.append({"role": role, "content": content})

        attachments_block = build_attachments_text_block(attachments, include_pdf_text=True)
        composed_text = f"{cad_context_text}\n\n"
        if attachments_block:
            composed_text += f"{attachments_block}\n\n"
        composed_text += f"SOLICITUD DEL ARQUITECTO:\n{user_text}"

        image_parts = [
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:{att.get('mime_type', 'image/png')};base64,{att['base64_data']}"
                },
            }
            for att in attachments
            if att.get("kind") == "image" and att.get("base64_data")
        ]

        if image_parts:
            user_content: Any = [{"type": "text", "text": composed_text}, *image_parts]
        else:
            user_content = composed_text

        messages.append({"role": "user", "content": user_content})

        chosen_model = model or FALLBACK_MODELS[self.provider_id][0]
        model_leaf = chosen_model.split("/")[-1].lower()
        is_reasoning = model_leaf.startswith(("o1", "o3", "o4", "gpt-5"))
        req_kwargs: dict[str, Any] = {
            "model": chosen_model,
            "messages": messages,
        }
        if not is_reasoning:
            req_kwargs["temperature"] = 0.2

        # Activar json_object cuando el proveedor/modelo lo soporta
        use_json_mode = self.provider_id in ("openai", "openrouter") and not is_reasoning
        if use_json_mode:
            req_kwargs["response_format"] = {"type": "json_object"}

        try:
            completion = client.chat.completions.create(**req_kwargs)
        except Exception as exc:
            err_low = str(exc).lower()
            is_param_error = (
                ("400" in err_low or "invalid_request" in err_low or "unsupported" in err_low)
                and any(tok in err_low for tok in ("response_format", "json_object", "temperature"))
            )
            if is_param_error:
                if "response_format" in err_low or "json_object" in err_low:
                    req_kwargs.pop("response_format", None)
                if "temperature" in err_low:
                    req_kwargs.pop("temperature", None)
                try:
                    completion = client.chat.completions.create(**req_kwargs)
                except Exception as exc2:
                    raise self._friendly_error(exc2, chosen_model) from exc2
            else:
                raise self._friendly_error(exc, chosen_model) from exc

        raw_text = (completion.choices[0].message.content or "") if completion.choices else ""
        return parse_ai_response(raw_text)

    def _friendly_error(self, exc: Exception, model: str) -> RuntimeError:
        raw = str(exc)
        low = raw.lower()
        if "401" in raw or "invalid_api_key" in low or "unauthorized" in low:
            return RuntimeError(f"API Key inválida para {self.provider_id}. Revísala en Configuración (⚙️).")
        if "429" in raw or "rate_limit" in low or "quota" in low:
            return RuntimeError(f"Límite de cuota o velocidad alcanzado en {self.provider_id} ({model}).")
        if "404" in raw or "model_not_found" in low:
            return RuntimeError(f"El modelo '{model}' no está disponible en {self.provider_id}. Elige otro en Modelo ▾.")
        if "connection" in low and self.provider_id == "local":
            return RuntimeError("No se pudo conectar a Ollama / LM Studio. Asegúrate de que esté encendido en tu PC.")
        return RuntimeError(f"Error en {self.provider_id}: {raw[:220]}")
