import mimetypes

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.services.storage import get_storage

router = APIRouter(prefix="/api/media", tags=["media"])


@router.get("/stream/{storage_key:path}")
def stream_media(storage_key: str):
    """Serve stored media files with strict path-traversal protection and range support."""
    storage = get_storage()
    try:
        if not storage.exists(storage_key):
            raise HTTPException(status_code=404, detail="Media file not found")
        local_path = storage.get_local_path(storage_key)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid media path")

    ctype = mimetypes.guess_type(local_path.name)[0] or "application/octet-stream"
    return FileResponse(path=local_path, media_type=ctype, content_disposition_type="inline")
