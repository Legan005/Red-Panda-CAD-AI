"""Versión de la aplicación y comprobador opcional y no bloqueante de actualizaciones en GitHub Releases."""

from __future__ import annotations

import re
from typing import Any

import httpx

APP_VERSION = "1.1.0"

# Repositorio oficial en GitHub (activa el botón en el menú de inicio y el aviso de nuevas versiones).
GITHUB_REPO = "Legan005/Red-Panda-CAD-AI"


def get_github_repo_url() -> str:
    repo = GITHUB_REPO.strip().strip("/")
    return f"https://github.com/{repo}" if repo else ""


def _parse_semver(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(tag or ""))
    return tuple(int(n) for n in nums[:3]) if nums else (0, 0, 0)


def check_latest_release(timeout_s: float = 4.0) -> dict[str, Any]:
    """Consulta silenciosamente la última versión en GitHub Releases (nunca bloquea ni falla)."""
    base = {
        "current": APP_VERSION,
        "available": False,
        "latest": APP_VERSION,
        "url": "",
        "configured": bool(GITHUB_REPO.strip()),
    }
    repo = GITHUB_REPO.strip().strip("/")
    if not repo:
        return base

    try:
        resp = httpx.get(
            f"https://api.github.com/repos/{repo}/releases/latest",
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"RedPandaCADAI/{APP_VERSION}",
            },
            timeout=timeout_s,
            follow_redirects=True,
        )
        if resp.status_code != 200:
            return base
        data = resp.json()
        latest_tag = str(data.get("tag_name") or "").strip().lstrip("vV")
        html_url = str(data.get("html_url") or f"https://github.com/{repo}/releases/latest").strip()
        if latest_tag and _parse_semver(latest_tag) > _parse_semver(APP_VERSION):
            return {
                "current": APP_VERSION,
                "available": True,
                "latest": latest_tag,
                "url": html_url,
                "configured": True,
            }
    except Exception:
        pass
    return base
