"""Procesamiento de archivos adjuntos: imágenes (Base64 + miniaturas), documentos y archivos CAD."""

from __future__ import annotations

import base64
import io
import mimetypes
import uuid
from pathlib import Path
from typing import Any

from PIL import Image

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
DOC_EXTS = {".pdf", ".txt", ".csv", ".xlsx", ".docx", ".md", ".lsp"}
CAD_EXTS = {".dwg", ".dxf"}
SUPPORTED_EXTS = IMAGE_EXTS | DOC_EXTS | CAD_EXTS

MAX_DOC_CHARS = 24000
MAX_RAW_PDF_BYTES = 15 * 1024 * 1024  # 15 MB para envío directo a Gemini
MAX_IMAGE_DIM = 2048
THUMBNAIL_DIM = 240


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def _process_image_bytes(raw_bytes: bytes, ext: str, name: str, path_str: str = "") -> dict[str, Any]:
    with Image.open(io.BytesIO(raw_bytes)) as img:
        width, height = img.size
        fmt = "PNG" if ext == ".png" else ("WEBP" if ext == ".webp" else "JPEG")
        mime_type = {
            "PNG": "image/png",
            "WEBP": "image/webp",
            "JPEG": "image/jpeg",
        }[fmt]

        # Normalizar modo de color (evita crash con imágenes CMYK/YCbCr en PNG/WEBP/JPEG)
        work_img = img.copy()
        if fmt == "JPEG" and work_img.mode not in ("RGB", "L"):
            work_img = work_img.convert("RGB")
        elif fmt in ("PNG", "WEBP") and work_img.mode not in ("RGB", "RGBA", "L", "LA", "P"):
            work_img = work_img.convert("RGB")

        # Redimensionar solo si excede MAX_IMAGE_DIM para mantener buena nitidez sin saturar la API
        if max(work_img.size) > MAX_IMAGE_DIM:
            work_img.thumbnail((MAX_IMAGE_DIM, MAX_IMAGE_DIM), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        save_kwargs = {"quality": 88} if fmt in ("JPEG", "WEBP") else {"optimize": True}
        work_img.save(buf, format=fmt, **save_kwargs)
        encoded_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        # Miniatura ligera para la interfaz y el historial SQLite
        thumb_img = img.copy()
        if thumb_img.mode not in ("RGB", "RGBA"):
            thumb_img = thumb_img.convert("RGB")
        thumb_img.thumbnail((THUMBNAIL_DIM, THUMBNAIL_DIM), Image.Resampling.LANCZOS)
        thumb_buf = io.BytesIO()
        if thumb_img.mode == "RGBA":
            thumb_img.save(thumb_buf, format="PNG", optimize=True)
            thumb_mime = "image/png"
        else:
            thumb_img.save(thumb_buf, format="JPEG", quality=78)
            thumb_mime = "image/jpeg"
        thumb_b64 = base64.b64encode(thumb_buf.getvalue()).decode("ascii")

    return {
        "id": uuid.uuid4().hex[:10],
        "name": name,
        "kind": "image",
        "ext": ext,
        "path": path_str,
        "mime_type": mime_type,
        "size_label": format_size(len(raw_bytes)),
        "summary": f"Imagen {width}x{height} px",
        "thumbnail_data_url": f"data:{thumb_mime};base64,{thumb_b64}",
        "base64_data": encoded_b64,
        "extracted_text": "",
    }


def _extract_pdf_text(raw_bytes: bytes) -> tuple[str, int]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(raw_bytes))
    num_pages = len(reader.pages)
    chunks: list[str] = []
    total = 0
    for idx, page in enumerate(reader.pages, start=1):
        try:
            text = (page.extract_text() or "").strip()
        except Exception:
            text = ""
        if text:
            header = f"--- Página {idx} de {num_pages} ---\n"
            piece = header + text + "\n"
            chunks.append(piece)
            total += len(piece)
            if total >= MAX_DOC_CHARS:
                chunks.append("\n[... Texto truncado por longitud ...]")
                break
    return "\n".join(chunks).strip(), num_pages


def _extract_xlsx_text(raw_bytes: bytes) -> tuple[str, int]:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(raw_bytes), data_only=True, read_only=True)
    try:
        sheet_names = wb.sheetnames
        chunks: list[str] = []
        total = 0
        for sname in sheet_names:
            ws = wb[sname]
            chunks.append(f"=== Hoja: {sname} ===")
            row_count = 0
            for row in ws.iter_rows(values_only=True):
                if not any(cell is not None and str(cell).strip() != "" for cell in row):
                    continue
                line = " | ".join("" if c is None else str(c).strip() for c in row)
                chunks.append(line)
                total += len(line) + 1
                row_count += 1
                if total >= MAX_DOC_CHARS or row_count >= 400:
                    chunks.append("[... Filas adicionales omitidas ...]")
                    break
            if total >= MAX_DOC_CHARS:
                break
        return "\n".join(chunks).strip(), len(sheet_names)
    finally:
        try:
            wb.close()
        except Exception:
            pass


def _extract_docx_text(raw_bytes: bytes) -> str:
    from docx import Document

    doc = Document(io.BytesIO(raw_bytes))
    parts: list[str] = []
    total = 0

    for para in doc.paragraphs:
        txt = para.text.strip()
        if txt:
            parts.append(txt)
            total += len(txt) + 1
            if total >= MAX_DOC_CHARS:
                break

    if total < MAX_DOC_CHARS and doc.tables:
        for t_idx, table in enumerate(doc.tables, start=1):
            parts.append(f"\n[Tabla {t_idx}]")
            for row in table.rows:
                line = " | ".join(cell.text.strip().replace("\n", " ") for cell in row.cells)
                if line.strip(" |"):
                    parts.append(line)
                    total += len(line) + 1
                    if total >= MAX_DOC_CHARS:
                        break
            if total >= MAX_DOC_CHARS:
                break

    text = "\n".join(parts).strip()
    if len(text) > MAX_DOC_CHARS:
        text = text[:MAX_DOC_CHARS] + "\n[... Texto truncado por longitud ...]"
    return text


def _extract_plain_text(raw_bytes: bytes) -> str:
    for enc in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw_bytes.decode("utf-8", errors="replace")

    if len(text) > MAX_DOC_CHARS:
        text = text[:MAX_DOC_CHARS] + "\n[... Texto truncado por longitud ...]"
    return text.strip()


def _process_document_bytes(raw_bytes: bytes, ext: str, name: str, path_str: str = "") -> dict[str, Any]:
    mime_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
    extracted_text = ""
    summary = f"Documento {ext.upper().lstrip('.')}"
    raw_pdf_b64 = ""

    if ext == ".pdf":
        mime_type = "application/pdf"
        extracted_text, pages = _extract_pdf_text(raw_bytes)
        summary = f"PDF · {pages} pág."
        if len(raw_bytes) <= MAX_RAW_PDF_BYTES:
            raw_pdf_b64 = base64.b64encode(raw_bytes).decode("ascii")
    elif ext == ".xlsx":
        extracted_text, sheets = _extract_xlsx_text(raw_bytes)
        summary = f"Excel · {sheets} hoja(s)"
    elif ext == ".docx":
        extracted_text = _extract_docx_text(raw_bytes)
        summary = "Documento Word"
    else:
        extracted_text = _extract_plain_text(raw_bytes)
        summary = f"Texto {ext.upper().lstrip('.')}"

    return {
        "id": uuid.uuid4().hex[:10],
        "name": name,
        "kind": "document",
        "ext": ext,
        "path": path_str,
        "mime_type": mime_type,
        "size_label": format_size(len(raw_bytes)),
        "summary": summary,
        "thumbnail_data_url": "",
        "base64_data": raw_pdf_b64,  # Se usa para enviar PDF directo en Gemini
        "extracted_text": extracted_text,
    }


def _process_cad_file(name: str, ext: str, path_str: str, size_bytes: int = 0) -> dict[str, Any]:
    lisp_path = path_str.replace("\\", "/") if path_str else ""
    summary = "Archivo CAD listo para insertar" if path_str else "CAD (sin ruta local)"
    return {
        "id": uuid.uuid4().hex[:10],
        "name": name,
        "kind": "cad",
        "ext": ext,
        "path": path_str,
        "lisp_path": lisp_path,
        "mime_type": "application/acad",
        "size_label": format_size(size_bytes) if size_bytes else "",
        "summary": summary,
        "thumbnail_data_url": "",
        "base64_data": "",
        "extracted_text": "",
    }


def process_file_from_path(file_path: str) -> dict[str, Any]:
    """Procesa un archivo local desde su ruta real en Windows."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"No se encontró el archivo: {file_path}")

    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTS:
        raise ValueError(
            f"Formato no soportado ({ext}). Usa imágenes (PNG, JPG, WEBP), "
            "documentos (PDF, TXT, CSV, XLSX, DOCX) o archivos CAD (DWG, DXF)."
        )

    size_bytes = path.stat().st_size
    if ext in CAD_EXTS:
        return _process_cad_file(path.name, ext, str(path.resolve()), size_bytes)

    if size_bytes > 50 * 1024 * 1024:
        raise ValueError("El archivo supera el límite de 50 MB permitido para lectura directa.")

    raw_bytes = path.read_bytes()
    if ext in IMAGE_EXTS:
        return _process_image_bytes(raw_bytes, ext, path.name, str(path.resolve()))
    return _process_document_bytes(raw_bytes, ext, path.name, str(path.resolve()))


def process_file_from_base64(name: str, data_b64: str) -> dict[str, Any]:
    """Alternativa para archivos arrastrados desde HTML5 cuando no se obtuvo ruta local."""
    ext = Path(name).suffix.lower()
    if ext not in SUPPORTED_EXTS:
        raise ValueError(f"Formato no soportado: {ext}")

    # Limpiar prefijo data:...;base64, si viene incluido
    if "," in data_b64 and data_b64.startswith("data:"):
        data_b64 = data_b64.split(",", 1)[1]

    raw_bytes = base64.b64decode(data_b64)
    if ext in CAD_EXTS:
        return _process_cad_file(name, ext, "", len(raw_bytes))
    if ext in IMAGE_EXTS:
        return _process_image_bytes(raw_bytes, ext, name, "")
    return _process_document_bytes(raw_bytes, ext, name, "")
