from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from compute_atlas.api.models import ExportFile
from compute_atlas.config import get_settings

router = APIRouter(prefix="/v1/exports", tags=["exports"])

MEDIA_TYPES = {
    ".csv": "text/csv",
    ".json": "application/json",
    ".md": "text/markdown",
    ".zip": "application/zip",
}


def available() -> dict[str, Any]:
    directory = get_settings().export_dir
    if not directory.is_dir():
        return {}
    return {
        path.name: path
        for path in sorted(directory.iterdir())
        if path.is_file() and path.suffix in MEDIA_TYPES
    }


@router.get(
    "",
    response_model=list[ExportFile],
    summary="Full dataset downloads (regenerated after every ETL run)",
)
def list_exports(request: Request) -> Any:
    files = []
    for name, path in available().items():
        stat = path.stat()
        files.append(
            {
                "name": name,
                "size_bytes": stat.st_size,
                "generated_at": datetime.fromtimestamp(stat.st_mtime, UTC),
                "url": str(request.url_for("download_export", name=name)),
            }
        )
    return files


@router.get("/{name}", summary="Download one export file", response_class=FileResponse)
def download_export(name: str) -> FileResponse:
    path = available().get(name)
    if path is None:
        raise HTTPException(404, "not found")
    return FileResponse(path, media_type=MEDIA_TYPES[path.suffix], filename=name)
