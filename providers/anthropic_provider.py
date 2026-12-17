"""Proveedor nativo de Anthropic (Claude)."""

from __future__ import annotations

from typing import Any

import anthropic

from core.prompts import build_attachments_text_block, parse_ai_response
from providers.base import AIProvider, FALLBACK_MODELS


class AnthropicProvider(AIProvider):
    provider_id = "anthropic"

    def _client(self) -> anthropic.Anthropic:
        api_key = (self.config.get("api_key") or "").strip()
        if not api_key:
            raise ValueError("Falta la API Key de Anthropic (Claude).")
        return anthropic.Anthropic(api_key=api_key, timeout=150.0)

    def list_models(self) -> tuple[list[str], bool, str]:
        try:
            client = self._client()
            resp = client.models.list(limit=40)
            models = [m.id for m in resp.data if getattr(m, "id", "")]
            if not models:
                return FALLBACK_MODELS["anthropic"], False, "Usando lista de respaldo de Claude."
            return models, True, f"{len(models)} modelos cargados desde Anthropic."
        except Exception as exc:
            return (
                FALLBACK_MODELS["anthropic"],
                False,
                f"No se pudo consultar Anthropic ({exc}). Usando lista de respaldo.",
            )

    def test_connection(self) -> dict[str, Any]:
        models, is_live, msg = self.list_models()
        return {
            "ok": is_live,
            "message": f"Conexión exitosa con Anthropic. {msg}" if is_live else msg,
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
        messages: list[dict[str, Any]] = []

        for msg in history[-14:]:
            role = "assistant" if msg.get("role") == "assistant" else "user"
            content = msg.get("content", "")
            if role == "assistant" and msg.get("autolisp"):
                content = f"{content}\n\n[AutoLISP generado previamente]:\n{msg['autolisp']}"
            if content.strip():
                # Anthropic exige alternancia user/assistant
                if messages and messages[-1]["role"] == role:
                    messages[-1]["content"] += f"\n\n{content}"
                else:
                    messages.append({"role": role, "content": content})

        # Si el historial empieza en assistant, removerlo para cumplir la regla de Anthropic
        while messages and messages[0]["role"] != "user":
            messages.pop(0)

        attachments_block = build_attachments_text_block(attachments, include_pdf_text=False)
        composed_text = f"{cad_context_text}\n\n"
        if attachments_block:
            composed_text += f"{attachments_block}\n\n"
        composed_text += f"SOLICITUD DEL ARQUITECTO:\n{user_text}"

        content_blocks: list[dict[str, Any]] = []
        for att in attachments:
            if att.get("kind") == "image" and att.get("base64_data"):
                content_blocks.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": att.get("mime_type", "image/png"),
                            "data": att["base64_data"],
                        },
                    }
                )
            elif att.get("ext") == ".pdf" and att.get("base64_data"):
                content_blocks.append(
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": att["base64_data"],
                        },
                    }
                )
        content_blocks.append({"type": "text", "text": composed_text})

        if messages and messages[-1]["role"] == "user":
            messages.append({"role": "assistant", "content": "Entendido, continúa."})

        messages.append({"role": "user", "content": content_blocks})

        chosen_model = model or FALLBACK_MODELS["anthropic"][0]
        low_model = chosen_model.lower()
        if "claude-3-5-" in low_model or "claude-3.5" in low_model:
            max_tok = 8192
        elif "claude-3-" in low_model and "3-7" not in low_model:
            max_tok = 4096
        else:
            max_tok = 12000

        try:
            resp = client.messages.create(
                model=chosen_model,
                max_tokens=max_tok,
                temperature=0.2,
                system=system_prompt,
                messages=messages,
            )
        except Exception as exc:
            raw = str(exc)
            low = raw.lower()
            if "401" in raw or "authentication" in low or "invalid x-api-key" in low:
                raise RuntimeError("API Key de Anthropic (Claude) inválida. Revísala en Configuración (⚙️).") from exc
            if "429" in raw or "rate_limit" in low:
                raise RuntimeError("Límite de velocidad alcanzado en Claude API. Espera unos segundos o cambia a claude-haiku-4-5.") from exc
            if "529" in raw or "overloaded" in low:
                raise RuntimeError("Los servidores de Claude están saturados en este momento. Intenta de nuevo en unos segundos.") from exc
            if "404" in raw or "not_found" in low:
                raise RuntimeError(f"El modelo '{chosen_model}' no está disponible en tu cuenta de Claude. Elige otro en Modelo ▾.") from exc
            if "credit balance" in low or "billing" in low:
                raise RuntimeError("Tu cuenta de Anthropic API no tiene saldo activo. Recuerda que para usar tu suscripción Claude Pro debes usar la pestaña «Claude» arriba, no «Chat API».") from exc
            raise RuntimeError(f"Error en Claude API: {raw[:220]}") from exc

        text_parts = [block.text for block in resp.content if getattr(block, "type", "") == "text"]
        raw_text = "\n".join(text_parts)
        return parse_ai_response(raw_text)
