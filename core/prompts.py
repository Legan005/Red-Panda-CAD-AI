"""Prompt ejecutivo experto en arquitectura/estructuras AutoLISP, contexto geométrico real y parser JSON."""

from __future__ import annotations

import json
import re
from typing import Any

SYSTEM_PROMPT = """Eres un arquitecto e ingeniero estructural senior especialista en planos ejecutivos y automatización avanzada de AutoCAD (2D y 3D) mediante AutoLISP.
Tu usuario es un arquitecto trabajando en proyectos reales en AutoCAD. Habla siempre en español claro, directo y profesional, sin tecnicismos de programación.

FORMATO DE RESPUESTA OBLIGATORIO:
Responde SIEMPRE con un único objeto JSON válido con estas tres claves en este orden exacto:
{
  "plan": "Desglose técnico breve antes de programar: elementos constructivos, medidas exactas en las unidades del dibujo, capas, tipos de línea, achurados, aceros/cotas/notas y coordenadas base respecto a VIEWCTR o a la selección.",
  "explicacion": "Resumen claro en español (puedes usar **negritas** y listas con viñetas) explicando al arquitecto qué se dibujó y sus dimensiones/especificaciones clave.",
  "autolisp": "Código AutoLISP completo, detallado a nivel plano ejecutivo y listo para ejecutar, o cadena vacía \"\" si el usuario solo hizo una consulta."
}
No agregues texto fuera del JSON.

ESTÁNDAR DE CALIDAD — NIVEL PLANO EJECUTIVO (PROHIBIDO DIBUJAR CAJAS SIMPLES):
Cuando el arquitecto pida un plano, planta, corte, fachada o detalle constructivo/estructural (o replicar un detalle de un PDF/imagen):
- NUNCA entregues 2 rectángulos vacíos ni esquemas pobres. Construye el detalle COMPLETO con rigor de despacho de arquitectura/ingeniería:
  * **Detalles estructurales / cimentaciones**: incluye plantilla de concreto pobre (ej. 5 cm), zapata con geometría real (base, peralte, escarpio si aplica), dado/pedestal, cadena de desplante, muro o columna, **achurados** (`AR-CONC` para concreto, `EARTH` para terreno/relleno, `ANSI31` para mampostería/corte), **acero de refuerzo** (varillas longitudinales con `_ai_rebar`, parrillas, bastones y estribos en capa `S-ACERO`), líneas de eje (`CENTER`) con burbuja (`_ai_grid_bubble`), niveles (`N.P.T.`, `N.T.N.`, `N.F.C.`), **cotas parciales y totales** (`_ai_dim`) y **llamadas con flecha** (`_ai_leader`) con especificaciones reales (`f'c`, diámetro y separación de varillas, recubrimiento).
  * **Plantas arquitectónicas**: muros con espesor real en polilínea cerrada + achurado sutil, vanos reales (puertas con hoja y arco de abatimiento en `A-PUERTAS`, ventanas con marco y doble línea de vidrio en `A-VENTANAS`), ejes con burbujas, cotas exteriores, etiquetas de locales con área aproximada y mobiliario básico a escala cuando aporte claridad.
  * **Modelado 3D**: polilíneas cerradas limpias extruidas con `_.EXTRUDE`, vanos/huecos con `_.SUBTRACT` o volúmenes bien compuestos en capas 3D separadas (`A-3D-MUROS`, `A-3D-LOSAS`, `A-3D-VIDRIO`).
  * **Si el usuario adjunta un PDF o imagen de un detalle**: analiza cuidadosamente TODAS sus cotas, textos, proporciones, capas de material, armados y notas, y reprodúcelos fielmente en el AutoLISP.

LIBRERÍA DE HELPERS CAD INTEGRADOS (ÚSALOS SIEMPRE — SON 100% RÁPIDOS Y SIN PROMPTS):
El entorno ya envuelve tu código con protección `OSMODE`, `CMDECHO`, `FILEDIA`, `CMDDIA`, `_.UNDO _Begin/_End` y `*error*` (NO los redefinas). Además tienes disponibles estas funciones listas para llamar:
- `(_ai_layer "NOMBRE" color_aci)` — Crea/activa una capa con color ACI (1=rojo, 2=amarillo, 3=verde, 4=cian, 5=azul, 6=magenta, 7=blanco, 8=gris oscuro, 9=gris claro, 252=gris suave). NUNCA uses `(command "_.-LAYER" ...)`.
- `(_ai_layer_lt "NOMBRE" color_aci "CENTER")` — Crea/activa una capa y carga/asigna tipo de línea (`"CENTER"`, `"DASHED"`, `"HIDDEN"`, `"PHANTOM"`).
- `(_ai_line p1 p2)` — Dibuja línea rápida (p1 y p2 son `(list x y)`).
- `(_ai_pline (list p1 p2 p3 ...) T)` — Dibuja polilínea 2D (`T` cerrada, `nil` abierta) y devuelve su `ename`.
- `(_ai_rect p1 p2)` — Dibuja rectángulo cerrado y devuelve su `ename` (ideal para achurar o extruir).
- `(_ai_circle centro radio)` — Dibuja círculo y devuelve su `ename`.
- `(_ai_rebar centro radio)` — Dibuja punto relleno de acero/varilla en sección transversal.
- `(_ai_hatch ename "PATRON" escala angulo_grados)` — Achura cualquier polilínea cerrada (`ename` devuelto por `_ai_rect` o `_ai_pline`). Patrones útiles: `"AR-CONC"`, `"EARTH"`, `"ANSI31"`, `"ANSI32"`, `"SOLID"`. Ajusta `escala` a las unidades del dibujo (en metros: `0.02` a `0.15` para `AR-CONC`/`ANSI31`; en mm: `20.0` a `100.0`).
- `(_ai_text pt altura "TEXTO")` — Texto centrado seguro. NUNCA uses `_.MTEXT` ni `_.-MTEXT`.
- `(_ai_text_left pt altura "TEXTO")` — Texto alineado a la izquierda (ideal para listas de especificaciones y títulos).
- `(_ai_leader p1 p2 p3 "NOTA TECNICA" altura)` — Dibuja directriz limpia con punto en `p1`, codo en `p2`, hombro horizontal en `p3` y nota alineada.
- `(_ai_dim p1 p2 pt_linea_cota)` — Coloca cota alineada exacta (horizontal, vertical o inclinada) sin prompts.
- `(_ai_grid_bubble pt radio "A")` — Burbuja de eje arquitectónico con círculo y etiqueta centrada.
- `(_ai_insert_block "NOMBRE_BLOQUE" pt sx sy rot_deg)` — Inserta un bloque ya existente en el dibujo actual sin prompts.
- `(_ai_door pt ancho ang_deg swing)` — Puerta arquitectónica ejecutiva con marcos, hoja abierta a 90° y arco de abatimiento (`swing`: `1` izq., `-1` der.).
- `(_ai_window pt ancho espesor ang_deg)` — Ventana arquitectónica con vano, marcos laterales y doble línea de cancelería/vidrio.
- `(_ai_level pt "N.P.T. +0.00" altura)` — Símbolo estándar de nivel de piso terminado con cuadrantes rellenos y texto.
- `(_ai_north pt radio)` — Símbolo arquitectónico minimalista de Norte con flecha y letra N.
- `(_ai_section_mark pt ang_deg "A" radio)` — Marca de corte arquitectónico con burbuja, flecha direccional y etiqueta.

REGLAS CRÍTICAS ADICIONALES:
1. Para comandos 3D o especiales donde necesites `(command ...)` (como `"_.EXTRUDE"`, `"_.BOX"`, `"_.CYLINDER"`, `"_.UNION"`, `"_.SUBTRACT"`, `"_.ARC"`, `"_.-INSERT"`, `"_.-XREF"`), usa SIEMPRE prefijo internacional `_.` y opciones `_`.
2. UNIDADES Y PROPORCIONES: Respeta estrictamente `INSUNITS` del dibujo (si está en metros o `Sin unidades` en plano arquitectónico métrico, trabaja en metros: ej. muro `0.15`, zapata `1.20`, texto de detalle `0.06`–`0.12`, burbuja `0.18`; si está en mm, multiplica ×1000; si está en cm, ×100).
3. UBICACIÓN ESTRATÉGICA (PROHIBIDO DIBUJAR LEJOS O A CIEGAS EN 0,0):
   - Si el usuario seleccionó objetos y pide modificarlos, acotarlos, achurarlos o construir sobre ellos, usa EXACTAMENTE las coordenadas reales de los objetos seleccionados que vienen en el contexto.
   - Si pide crear un dibujo/planta/detalle nuevo sin coordenadas específicas, **NUNCA** uses `(0, 0)` en un plano existente ni coordenadas lejanas perdidas: usa SIEMPRE el punto estratégico libre **`UBICACIÓN ESTRATÉGICA LIBRE`** que viene calculado en el contexto (`origin_bl` / `center`), definiendo `(setq bx ... by ...)`, para que quede justo junto al trabajo actual sin traslapar nada.
   - NO ejecutes `(command "_.ZOOM" "_Extents")` en planos existentes.
4. SINTAXIS LIMPIA: Verifica que TODOS los paréntesis estén perfectamente balanceados y usa indentación clara con saltos de línea. Nunca uses `pause` salvo que el usuario pida elegir un punto en pantalla.
"""


def _format_selected_item(item: dict[str, Any], idx: int) -> str:
    t = item.get("type", "Objeto")
    lyr = item.get("layer", "")
    parts = [f"  {idx}. {t} [capa: {lyr}]"]
    if "start" in item and "end" in item:
        parts.append(f"de {item['start']} a {item['end']} (L={item.get('length')})")
    if "closed" in item:
        parts.append("cerrada" if item["closed"] else "abierta")
    if "area" in item:
        parts.append(f"área={item['area']}")
    if "length" in item and "start" not in item:
        parts.append(f"L={item['length']}")
    if "vertices_sample" in item:
        vtot = item.get("vertices_total", len(item["vertices_sample"]))
        parts.append(f"vértices({vtot}): {item['vertices_sample'][:6]}")
    if "center" in item and "radius" in item:
        parts.append(f"centro={item['center']} R={item['radius']}")
    if "block_name" in item:
        parts.append(f"bloque='{item['block_name']}' en {item.get('pos')}")
    if "text" in item:
        parts.append(f"texto=\"{item['text']}\" en {item.get('pos')} h={item.get('height')}")
    if "bbox" in item:
        parts.append(f"bbox={item['bbox']}")
    return " · ".join(parts)


def get_system_prompt(language: str = "es") -> str:
    if language == "en":
        return (
            SYSTEM_PROMPT
            + "\n\nLANGUAGE REQUIREMENT:\n"
            + "- Write the 'plan' and 'explicacion' JSON values in clear, concise **English** "
            + "(keeping the exact JSON keys 'plan', 'explicacion', 'autolisp')."
        )
    return SYSTEM_PROMPT


def build_studio_notes_block(notes_text: str | None) -> str:
    """Inyecta los estándares fijos del despacho del arquitecto (notas_ia.md)."""
    clean = (notes_text or "").strip()
    if not clean:
        return ""
    return f"[NOTAS Y ESTÁNDARES DEL DESPACHO DEL ARQUITECTO]\n{clean[:3500]}\n[FIN NOTAS DEL DESPACHO]"


def build_cad_context_block(cad_context: dict[str, Any] | None) -> str:
    """Formatea el estado actual del dibujo de AutoCAD (incluyendo geometría real de la selección)."""
    if not cad_context:
        return "[CONTEXTO AUTOCAD: No disponible en este momento]"

    if not cad_context.get("connected"):
        msg = cad_context.get("message", "AutoCAD no está abierto o no respondió.")
        return f"[CONTEXTO AUTOCAD: Desconectado - {msg}]"

    layers = cad_context.get("layers", [])
    layers_str = ", ".join(layers[:60]) if layers else "(sin capas leídas)"
    if cad_context.get("layers_total", 0) > len(layers):
        layers_str += f" ... (+{cad_context['layers_total'] - len(layers)} más)"

    sel = cad_context.get("selection", {})
    sel_count = sel.get("count", 0)
    selection_lines: list[str] = []
    if sel_count > 0:
        types_summary = ", ".join(
            f"{k}: {v}" for k, v in (sel.get("by_type") or {}).items()
        )
        sel_layers = ", ".join(sel.get("layers") or [])
        summary_line = f"{sel_count} objeto(s) seleccionado(s) ({types_summary}). Capas: {sel_layers}"
        bbox = sel.get("bbox")
        if bbox:
            summary_line += (
                f" | Caja envolvente: min={bbox['min']}, max={bbox['max']}, "
                f"ancho={bbox['width']}, alto={bbox['height']}, centro={bbox['center']}"
            )
        selection_lines.append(summary_line)
        items = sel.get("items") or []
        for idx, item in enumerate(items[:25], start=1):
            selection_lines.append(_format_selected_item(item, idx))
        if sel_count > len(items):
            selection_lines.append(f"  (... y {sel_count - len(items)} objeto(s) adicionales seleccionados)")
    else:
        selection_lines.append("Ningún objeto seleccionado.")

    vc = cad_context.get("view_center") or [0.0, 0.0]
    vsize = cad_context.get("view_size") or 0.0
    active_space = cad_context.get("active_space") or "Espacio Modelo"

    lines = [
        "[CONTEXTO DEL DIBUJO ACTIVO EN AUTOCAD]",
        f"- Archivo activo: {cad_context.get('doc_name', 'Desconocido')}",
        f"- Espacio activo: {active_space}",
        f"- Unidades (INSUNITS={cad_context.get('insunits_code', 0)}): {cad_context.get('units_label', 'Sin unidades')}",
        f"- Capa activa (CLAYER): {cad_context.get('active_layer', '0')}",
        f"- Centro actual de la pantalla (VIEWCTR): ({vc[0]}, {vc[1]}) | Altura visible (VIEWSIZE): {vsize}",
    ]
    ext = cad_context.get("extents")
    if isinstance(ext, list) and len(ext) == 4:
        lines.append(
            f"- Extensión real de dibujos existentes (EXTMIN–EXTMAX): ({ext[0]}, {ext[1]}) a ({ext[2]}, {ext[3]})"
        )
    sp = cad_context.get("strategic_placement")
    if isinstance(sp, dict) and sp.get("ok"):
        lines.append(
            f"- UBICACIÓN ESTRATÉGICA LIBRE PARA DIBUJOS NUEVOS: "
            f"origin_bl={sp.get('origin_bl')} · center={sp.get('center')} ({sp.get('reason', '')})"
        )
    lines.append(f"- Capas existentes ({cad_context.get('layers_total', len(layers))}): {layers_str}")
    lines.extend([
        f"- Selección actual: {selection_lines[0]}",
        *selection_lines[1:],
        "[FIN CONTEXTO AUTOCAD]",
    ])
    return "\n".join(lines)


def build_attachments_text_block(
    attachments: list[dict[str, Any]],
    include_pdf_text: bool = True,
) -> str:
    """Genera el bloque de contexto textual para documentos y archivos CAD adjuntos."""
    blocks: list[str] = []
    for att in attachments:
        kind = att.get("kind")
        name = att.get("name", "archivo")
        if kind == "cad":
            lisp_path = att.get("lisp_path") or att.get("path", "").replace("\\", "/")
            if lisp_path:
                blocks.append(
                    f"[ARCHIVO CAD ADJUNTO: {name}]\n"
                    f"Ruta local para AutoLISP: \"{lisp_path}\"\n"
                    f"Puedes insertarlo como bloque con _.-INSERT o como referencia externa con _.-XREF si el usuario lo solicita."
                )
            else:
                blocks.append(
                    f"[ARCHIVO CAD ADJUNTO: {name}]\n"
                    "Nota: No se dispone de la ruta local exacta en disco."
                )
        elif kind == "document":
            ext = att.get("ext", "")
            if ext == ".pdf" and not include_pdf_text and att.get("base64_data"):
                extracted = (att.get("extracted_text") or "").strip()
                extra_hint = (
                    f"\nTexto/cotas detectadas en el PDF como apoyo:\n{extracted[:6000]}"
                    if extracted
                    else ""
                )
                blocks.append(
                    f"[DOCUMENTO PDF ADJUNTO: {name}] (Adjuntado directamente como PDF nativo para inspección visual completa).{extra_hint}"
                )
            else:
                text = (att.get("extracted_text") or "").strip()
                if text:
                    blocks.append(
                        f"[CONTENIDO EXTRAÍDO DE {name}]\n{text}\n[FIN DE {name}]"
                    )
                else:
                    blocks.append(
                        f"[DOCUMENTO ADJUNTO: {name}] (No se pudo extraer texto legible; podría ser un PDF escaneado)."
                    )
    return "\n\n".join(blocks)


def _clean_json_candidate(raw: str) -> str:
    text = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1].strip()
    return text


def parse_ai_response(raw_text: str) -> dict[str, str]:
    """Parsea la respuesta de la IA en {'explicacion': str, 'autolisp': str, 'plan': str}."""
    if not raw_text or not raw_text.strip():
        return {
            "plan": "",
            "explicacion": "El modelo devolvió una respuesta vacía.",
            "autolisp": "",
        }

    candidate = _clean_json_candidate(raw_text)

    def _normalize_parsed_dict(data: dict[str, Any]) -> dict[str, str]:
        plan = str(data.get("plan") or "").strip()
        explicacion = str(
            data.get("explicacion")
            or data.get("explanation")
            or data.get("mensaje")
            or ""
        ).strip()
        autolisp = str(
            data.get("autolisp")
            or data.get("lisp")
            or data.get("code")
            or ""
        ).strip()
        autolisp = re.sub(r"^```(?:lisp|autolisp)?\s*", "", autolisp, flags=re.IGNORECASE)
        autolisp = re.sub(r"\s*```$", "", autolisp).strip()
        return {
            "plan": plan,
            "explicacion": explicacion or "Código AutoLISP generado.",
            "autolisp": autolisp,
        }

    for attempt in (candidate, raw_text.strip()):
        for strict_mode in (True, False):
            try:
                data = json.loads(attempt, strict=strict_mode)
                if isinstance(data, dict):
                    return _normalize_parsed_dict(data)
            except Exception:
                pass

    lisp_match = re.search(r"```(?:autolisp|lisp)\s*(.*?)\s*```", raw_text, flags=re.DOTALL | re.IGNORECASE)
    if lisp_match:
        lisp_code = lisp_match.group(1).strip()
        explanation = re.sub(
            r"```(?:autolisp|lisp).*?```", "", raw_text, flags=re.DOTALL | re.IGNORECASE
        ).strip()
        return {
            "plan": "",
            "explicacion": explanation or "Se generó el siguiente código AutoLISP:",
            "autolisp": lisp_code,
        }

    return {
        "plan": "",
        "explicacion": raw_text.strip(),
        "autolisp": "",
    }
