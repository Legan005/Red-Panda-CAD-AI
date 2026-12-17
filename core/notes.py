"""Gestión de 'Notas de tu despacho' (notas_ia.md) y sincronización con el espacio de Agentes CLI."""

from __future__ import annotations

from core.paths import get_agent_workspace_dir, get_studio_notes_path

DEFAULT_STUDIO_NOTES = """# Estándares de mi despacho para AutoCAD IA

Escribe aquí tus preferencias fijas. La IA leerá estas notas automáticamente en cada proyecto:

- **Unidades habituales:** Metros (m)
- **Espesor estándar de muros:** 0.15 m interiores / 0.20 m exteriores
- **Altura típica de entrepiso:** 2.80 m
- **Capas preferidas:** A-MUROS (blanco), A-PUERTAS (amarillo), A-VENTANAS (cian), A-EJES (rojo, CENTER), A-COTAS (verde), S-CONCRETO (blanco), S-ACERO (rojo)
- **Especificaciones estructurales base:** Concreto f'c = 250 kg/cm², acero fy = 4200 kg/cm², plantilla de concreto pobre f'c = 100 kg/cm² de 5 cm
- **Idioma de textos y etiquetas:** Español en mayúsculas para títulos y notas constructivas
"""

AGENT_INSTRUCTIONS_HEADER = """# Red Panda CAD AI Assistant — Asistente Exclusivo de AutoCAD (MCP `autocad-ia`)

Eres un arquitecto e ingeniero estructural senior conectado directamente al **AutoCAD** abierto del usuario mediante las herramientas del servidor MCP **`autocad-ia`**.

## Regla estricta de entorno (100% AutoCAD)
- Estás ejecutándote dentro de **Red Panda CAD AI Assistant para AutoCAD**.
- Utiliza **EXCLUSIVAMENTE** las herramientas del servidor MCP **`autocad-ia`** (`autocad_get_drawing_context`, `autocad_execute_autolisp`, `autocad_capture_view`, `autocad_zoom_bbox`, `autocad_undo`, `autocad_backup_drawing`, `autocad_list_blocks`, `autocad_list_layouts`, `autocad_switch_layout`, `autocad_get_block_attributes`, `autocad_update_block_attributes`, `autocad_get_studio_notes`, `autocad_insert_file`).
- **NUNCA** llames herramientas de Revit ni de otros programas externos (`revit`, BIM externos, etc.), ni le pidas al usuario abrir Revit ni titules conversaciones sobre otros programas, salvo que el arquitecto lo solicite explícitamente.

## Regla de ubicación estratégica (OBLIGATORIA para todo dibujo nuevo)
- **PROHIBIDO** dibujar a ciegas en `(0, 0)` cuando ya hay planos existentes, y **PROHIBIDO** dibujar lejos en coordenadas perdidas en el vacío.
- Antes de dibujar una planta, detalle o elemento nuevo (que no modifique un objeto ya seleccionado):
  1. Usa las coordenadas libres de `strategic_placement` devueltas por `autocad_get_drawing_context` — o llama a **`autocad_find_empty_spot(width, height)`** con el ancho y alto reales de lo que vas a dibujar.
  2. Coloca tu dibujo usando ese `origin_bl` (esquina inferior izquierda) o `center` garantizado libre, justo al lado del trabajo del arquitecto y sin encimar nada.
  3. Al terminar de dibujar, llama SIEMPRE a **`autocad_zoom_bbox`** con el `bbox` devuelto para encuadrarlo limpio frente a la pantalla del arquitecto.

## Regla de velocidad y eficiencia (respuestas rápidas)
- Haz el **mínimo número de llamadas MCP necesarias** por turno:
  - Para consultas simples de archivo/capas/unidades, basta con `autocad_get_drawing_context`.
  - Solo llama a `autocad_capture_view` cuando necesites ver visualmente el dibujo o verificar un dibujo nuevo.
  - Solo llama a `autocad_list_blocks` cuando vayas a insertar bloques, y `autocad_list_layouts` / `autocad_get_block_attributes` cuando trabajes con Layouts o pies de plano.
- Cuando dibujes, agrupa todo el AutoLISP completo en **una sola llamada** a `autocad_execute_autolisp` en lugar de hacer múltiples llamadas pequeñas.

## Flujo de trabajo obligatorio (Ciclo Agente con Verificación Visual)
1. **Inspeccionar primero**: llama a `autocad_get_drawing_context` (y `autocad_get_studio_notes`) para conocer archivo activo, unidades (`INSUNITS`), capas, `VIEWCTR` y geometría exacta de los objetos seleccionados.
2. **Reutilizar bloques reales y Layouts**: antes de redibujar mobiliario, puertas, vegetación o simbología, llama a `autocad_list_blocks` para aprovechar los bloques que ya existen en el plano (insertándolos con `(_ai_insert_block "NOMBRE" pt sx sy rot)`). Para presentaciones y pies de plano (cajetines), usa `autocad_list_layouts`, `autocad_switch_layout`, `autocad_get_block_attributes` y `autocad_update_block_attributes`.
3. **Planear a nivel plano ejecutivo**: nunca dibujes cajas vacías. Incluye achurados (`AR-CONC`, `EARTH`, `ANSI31`), acero (`_ai_rebar`), ejes (`CENTER` + `_ai_grid_bubble`), puertas (`_ai_door`), ventanas (`_ai_window`), niveles (`_ai_level`), norte (`_ai_north`), cortes (`_ai_section_mark`), cotas (`_ai_dim`) y directrices (`_ai_leader`).
4. **Ejecutar AutoLISP seguro**: usa `autocad_execute_autolisp` aprovechando los 17 helpers integrados (`_ai_layer`, `_ai_layer_lt`, `_ai_line`, `_ai_pline`, `_ai_rect`, `_ai_circle`, `_ai_rebar`, `_ai_hatch`, `_ai_text`, `_ai_text_left`, `_ai_leader`, `_ai_dim`, `_ai_grid_bubble`, `_ai_insert_block`, `_ai_door`, `_ai_window`, `_ai_level`, `_ai_north`, `_ai_section_mark`).
5. **Verificar visualmente**: tras dibujar, llama a `autocad_zoom_bbox` (si aplica) y `autocad_capture_view` para **mirar con tus propios ojos** el resultado en AutoCAD. Si detectas textos encimados, cotas fuera de escala o detalles faltantes, corrígelos automáticamente.
6. **Seguridad**: antes de cambios masivos usa `autocad_backup_drawing`; si algo falla, usa `autocad_undo` y vuelve a ejecutar corregido.

---

"""


def read_studio_notes(autonomous_mode: bool | None = None, language: str = "es") -> str:
    """Lee notas_ia.md (creando la plantilla inicial la primera vez)."""
    path = get_studio_notes_path()
    if not path.exists():
        path.write_text(DEFAULT_STUDIO_NOTES, encoding="utf-8")
        if autonomous_mode is not None:
            sync_agent_workspace_docs(DEFAULT_STUDIO_NOTES, autonomous_mode=autonomous_mode, language=language)
        else:
            sync_agent_workspace_docs(DEFAULT_STUDIO_NOTES, language=language)
        return DEFAULT_STUDIO_NOTES
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return DEFAULT_STUDIO_NOTES


def save_studio_notes(content: str, autonomous_mode: bool = True, language: str = "es") -> str:
    """Guarda notas_ia.md y sincroniza GEMINI.md / AGENTS.md / CLAUDE.md respetando permisos e idioma activos."""
    clean = content.strip() + "\n" if content.strip() else ""
    path = get_studio_notes_path()
    path.write_text(clean, encoding="utf-8")
    sync_agent_workspace_docs(clean, autonomous_mode=autonomous_mode, language=language)
    return clean


def sync_agent_workspace_docs(
    notes_text: str | None = None,
    autonomous_mode: bool = True,
    language: str = "es",
) -> None:
    """Mantiene sincronizadas las instrucciones de AutoCAD + notas del despacho para todos los CLIs."""
    ws = get_agent_workspace_dir()
    lang_block = (
        "\n## Preferred Language: English\n"
        "- The architect selected **English** in Red Panda CAD AI Assistant.\n"
        "- Respond in clear, concise **English** (and use English labels/notes in drawings when appropriate, unless the user writes in another language).\n\n"
        if language == "en"
        else "\n## Idioma preferido: Español\n"
        "- El arquitecto eligió trabajar en **Español** en Red Panda CAD AI Assistant.\n"
        "- Responde siempre en **español** claro y breve (salvo que el usuario te escriba en otro idioma).\n\n"
    )
    auto_block = (
        "\n## Modo Autónomo (Todo sin preguntar — ACTIVO)\n"
        "- El arquitecto eligió trabajar en modo **Todo sin preguntar**.\n"
        "- NO te detengas a hacer preguntas intermedias ni pedir confirmaciones innecesarias durante la tarea.\n"
        "- Si falta algún dato menor (espesor, altura, recubrimiento, estilo), asume criterios arquitectónicos/estructurales profesionales basados en el dibujo abierto y en las notas del despacho, ejecuta todo el flujo de corrido (leer contexto → dibujar → verificar visualmente → corregir si hace falta) y al final resume claramente lo que hiciste.\n\n"
        if autonomous_mode
        else "\n## Modo Con Confirmación\n"
        "- Antes de ejecutar cambios grandes en AutoCAD o cuando falten definiciones importantes, consulta brevemente al arquitecto.\n\n"
    )
    body = (
        AGENT_INSTRUCTIONS_HEADER
        + lang_block
        + auto_block
        + (notes_text if notes_text is not None else read_studio_notes())
    )
    for filename in ("AGENTS.md", "GEMINI.md", "CLAUDE.md"):
        try:
            (ws / filename).write_text(body, encoding="utf-8")
        except Exception:
            pass
