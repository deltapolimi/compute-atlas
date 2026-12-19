from collections.abc import Iterator
from typing import Annotated
from urllib.parse import urlencode

from fastapi import Depends, Request
from sqlalchemy import Connection

from compute_atlas.db import get_engine


def get_connection() -> Iterator[Connection]:
    with get_engine().connect() as conn:
        yield conn


Conn = Annotated[Connection, Depends(get_connection)]


def page_links(
    request: Request, total: int, limit: int, offset: int
) -> tuple[str | None, str | None]:
    params = dict(request.query_params)

    def link(new_offset: int) -> str:
        params["offset"] = str(new_offset)
        params["limit"] = str(limit)
        return f"{request.url.path}?{urlencode(params)}"

    next_link = link(offset + limit) if offset + limit < total else None
    prev_link = link(max(offset - limit, 0)) if offset > 0 else None
    return next_link, prev_link


def split_param(value: str | None) -> list[str]:
    return [part.strip() for part in (value or "").split(",") if part.strip()]
