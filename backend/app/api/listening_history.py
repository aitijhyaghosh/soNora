from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from backend.app.schemas import ListeningHistoryRecord, ListeningHistoryBatch
from backend.app.schemas.ingest import IngestResult
from backend.app.services.preprocessor import (
    SUPPORTED_FORMATS,
    PreprocessingError,
    preprocess,
)

router = APIRouter()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@router.get("/", response_model=List[ListeningHistoryRecord])
async def get_listening_history():
    """Retrieve listening history records."""
    # Placeholder - will be implemented with data layer
    raise HTTPException(status_code=501, detail="Not implemented yet")


@router.post("/", status_code=status.HTTP_201_CREATED)
async def add_listening_history(records: List[ListeningHistoryRecord]):
    """Add new listening history records."""
    # Placeholder - will be implemented with data layer
    raise HTTPException(status_code=501, detail="Not implemented yet")


@router.post("/batch", status_code=status.HTTP_201_CREATED)
async def add_listening_history_batch(batch: ListeningHistoryBatch):
    """Add batch of listening history records."""
    # Placeholder - will be implemented with data layer
    raise HTTPException(status_code=501, detail="Not implemented yet")


@router.post("/upload", response_model=IngestResult)
async def upload_listening_history(
    file: UploadFile = File(...),
    source_platform: Optional[str] = Form(None),
) -> IngestResult:
    """Ingest a Spotify or Last.fm CSV or JSON export.

    Returns the normalized records, likely duplicates held out for review, and
    an audit of rejected and modified rows. `source_platform` fills rows that
    have no platform column.
    """
    file_format = Path(file.filename or "").suffix.lower().lstrip(".")
    if file_format not in SUPPORTED_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload a .csv or .json file",
        )

    payload = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(payload) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {MAX_UPLOAD_BYTES} bytes",
        )

    try:
        return await run_in_threadpool(
            preprocess, payload, file_format, source_platform=source_platform
        )
    except PreprocessingError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
