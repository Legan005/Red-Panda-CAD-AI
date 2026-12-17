"""Proveedor nativo de Google Gemini usando el SDK oficial google-genai."""

from __future__ import annotations

import base64
import re
import time
from typing import Any

from google import genai
from google.genai import types

from core.prompts import build_attachments_text_block, parse_ai_response
from providers.base import AIProvider, FALLBACK_MODELS


class GeminiProvider(AIProvider):
    provider_id = "gemini"

    def _client(self) -> genai.Client:
        api_key = (self.config.get("api_key") or "").strip()
        if not api_key:
            raise ValueError("Falta la API Key de Google Gemini.")
        return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=150_000))

    def list_models(self) -> tuple[list[str], bool, str]:
        try:
            client = self._client()
            raw_models: list[str] = []
            for m in client.models.list():
                name = getattr(m, "name", "") or ""
                if name.startswith("models/"):
                    name = name[len("models/") :]
                lower = name.lower()
                if not lower.startswith("gemini-"):
                    continue
                if any(
                    skip in lower
                    for skip in ("embedding", "imagen", "veo", "tts", "audio", "aqa", "robotics", "computer-use")
                ):
                    continue
                methods = getattr(m, "supported_actions", None) or getattr(
                    m, "supported_generation_methods", None
                )
                if methods and "generateContent" not in methods:
                    continue
                raw_models.append(name)

            if not raw_models:
                return FALLBACK_MODELS["gemini"], False, "Se cargó la lista de modelos de respaldo."

            # Ordenar dinámicamente priorizando la versión más reciente (ej. 3.5, 3.0, 2.5...)
            def _rank(model_name: str) -> tuple[float, int, int, str]:
                lower = model_name.lower()
                ver_match = re.search(r"gemini-(\d+(?:\.\d+)?)", lower)
                version = float(ver_match.group(1)) if ver_match else 0.0

                # Preferir estables sobre exp/preview/dated snapshots
                is_preview = 1 if any(k in lower for k in ("preview", "exp", "experimental")) else 0

                # Orden por familia dentro de la misma versión: flash -> flash-lite -> pro -> otros
                if "flash-lite" in lower:
                    tier = 1
                elif "flash" in lower:
                    tier = 0
                elif "pro" in lower:
                    tier = 2
                else:
                    tier = 3

                # Negativo en version para que las versiones más altas queden primero
                return (-version, is_preview, tier, lower)

            unique_sorted = sorted(set(raw_models), key=_rank)
            return unique_sorted, True, f"{len(unique_sorted)} modelos cargados desde Gemini."
        except Exception as exc:
            return (
                FALLBACK_MODELS["gemini"],
                False,
                f"No se pudo consultar la lista en línea ({exc}). Usando lista de respaldo.",
            )

    def test_connection(self) -> dict[str, Any]:
        try:
            client = self._client()
            # Consultar modelos valida la API Key sin gastar tokens
            models, is_live, msg = self.list_models()
            if not is_live:
                # Intentar un ping ligero para confirmar error real
                list(client.models.list())
            return {
                "ok": True,
                "message": f"Conexión exitosa con Google Gemini. {msg}",
                "models": models,
            }
        except Exception as exc:
            return {
                "ok": False,
                "message": f"Error al conectar con Gemini: {exc}",
                "models": FALLBACK_MODELS["gemini"],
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
        contents: list[types.Content] = []

        # Historial reciente normalizado (alternando user/model y empezando siempre en user)
        for msg in history[-14:]:
            role = "model" if msg.get("role") == "assistant" else "user"
            text = msg.get("content", "")
            if role == "model" and msg.get("autolisp"):
                text = f"{text}\n\n[AutoLISP generado previamente]:\n{msg['autolisp']}"
            if text.strip():
                if contents and contents[-1].role == role:
                    contents[-1].parts.append(types.Part.from_text(text=text))
                else:
                    contents.append(
                        types.Content(role=role, parts=[types.Part.from_text(text=text)])
                    )
        while contents and contents[0].role != "user":
            contents.pop(0)

        # Construir el turno actual multimodal
        current_parts: list[types.Part] = []

        # Contexto CAD + documentos de texto / rutas CAD
        attachments_block = build_attachments_text_block(attachments, include_pdf_text=False)
        composed_text = f"{cad_context_text}\n\n"
        if attachments_block:
            composed_text += f"{attachments_block}\n\n"
        composed_text += f"SOLICITUD DEL ARQUITECTO:\n{user_text}"
        current_parts.append(types.Part.from_text(text=composed_text))

        # Adjuntos binarios (imágenes y PDFs nativos para Gemini)
        for att in attachments:
            kind = att.get("kind")
            b64 = att.get("base64_data") or ""
            if kind == "image" and b64:
                current_parts.append(
                    types.Part.from_bytes(
                        data=base64.b64decode(b64),
                        mime_type=att.get("mime_type", "image/png"),
                    )
                )
            elif kind == "document" and att.get("ext") == ".pdf" and b64:
                current_parts.append(
                    types.Part.from_bytes(
                        data=base64.b64decode(b64),
                        mime_type="application/pdf",
                    )
                )

        if contents and contents[-1].role == "user":
            contents.append(
                types.Content(role="model", parts=[types.Part.from_text(text="Entendido, continúa.")])
            )
        contents.append(types.Content(role="user", parts=current_parts))

        response_schema = {
            "type": "OBJECT",
            "properties": {
                "plan": {"type": "STRING"},
                "explicacion": {"type": "STRING"},
                "autolisp": {"type": "STRING"},
            },
            "required": ["plan", "explicacion", "autolisp"],
        }

        gen_config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.2,
            max_output_tokens=16384,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        chosen_model = model or FALLBACK_MODELS["gemini"][0]
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=chosen_model,
                    contents=contents,
                    config=gen_config,
                )
                raw_text = getattr(response, "text", "") or ""
                return parse_ai_response(raw_text)
            except Exception as exc:
                last_exc = exc
                err_txt = str(exc)
                err_upper = err_txt.upper()

                # Cuota agotada / límite de plan gratuito (no sirve reintentar inmediatamente)
                if "RESOURCE_EXHAUSTED" in err_upper or "429" in err_txt or "QUOTA" in err_upper:
                    if "FREE TIER" in err_upper or "FREETIER" in err_upper or "PERDAY" in err_upper:
                        raise RuntimeError(
                            f"El modelo «{chosen_model}» superó el límite de tu plan gratuito de Google AI Studio. "
                            "Cambia a otro modelo en el selector superior (ej. gemini-3.5-flash o gemini-3.5-flash-lite) "
                            "o activa facturación en tu cuenta de Google AI Studio."
                        ) from exc
                    if attempt < 1:
                        time.sleep(2.0)
                        continue
                    raise RuntimeError(
                        f"Límite de velocidad alcanzado en «{chosen_model}» (429). "
                        "Espera unos segundos e intenta de nuevo o elige otro modelo arriba."
                    ) from exc

                if "404" in err_txt or "NOT_FOUND" in err_upper:
                    raise RuntimeError(
                        f"El modelo «{chosen_model}» ya no está disponible para tu cuenta. "
                        "Elige un modelo más reciente en el selector superior."
                    ) from exc

                is_transient = any(
                    k in err_upper for k in ("503", "UNAVAILABLE", "HIGH DEMAND", "OVERLOADED")
                )
                if is_transient and attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                if "503" in err_txt or "UNAVAILABLE" in err_upper:
                    raise RuntimeError(
                        f"El modelo «{chosen_model}» está temporalmente saturado en los servidores de Google (503). "
                        "Intenta de nuevo en unos segundos o elige otro modelo en el selector superior."
                    ) from exc
                raise

        assert last_exc is not None
        raise last_exc
