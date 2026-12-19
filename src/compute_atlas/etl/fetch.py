from pathlib import Path

import httpx

from compute_atlas.config import Settings


def fetch_text(location: str, settings: Settings) -> str:
    """Read a URL or a local path (used for fixtures and offline runs)."""
    if location.startswith(("http://", "https://")):
        response = httpx.get(
            location,
            headers={"User-Agent": settings.http_user_agent},
            timeout=settings.http_timeout_seconds,
            follow_redirects=True,
        )
        response.raise_for_status()
        response.encoding = response.encoding or "utf-8"
        return response.text.lstrip("﻿")
    path = Path(location.removeprefix("file://"))
    return path.read_text(encoding="utf-8-sig")
