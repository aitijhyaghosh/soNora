"""Import, retrieve, compare and export stored analyses."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from backend.app.api.listening_history import MAX_UPLOAD_BYTES
from backend.app.schemas.analysis import (
    AnalysisComparison,
    AnalysisSummary,
    ComparisonRequest,
    ExportResponse,
    ImportRequest,
    ImportResponse,
 )
from backend.app.schemas.recommendations import RecommendationsResponse
from backend.app.services import db as storage
from backend.app.services.analysis import build_export, compare_analyses, import_analysis
from backend.app.services.recommendations import build_recommendations
from backend.app.services.preprocessor import PreprocessingError

# JSON escaping can triple the size of non-ASCII file content.
MAX_BODY_BYTES = 3 * MAX_UPLOAD_BYTES + 64 * 1024


def _too_large(limit: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        detail=f"File exceeds {limit} bytes",
    )


class _LimitedRequest(Request):
    """Stops reading the body once it passes MAX_BODY_BYTES."""

    async def body(self) -> bytes:
        if not hasattr(self, "_body"):
            body = bytearray()
            async for chunk in self.stream():
                body += chunk
                if len(body) > MAX_BODY_BYTES:
                    raise _too_large(MAX_UPLOAD_BYTES)
            self._body = bytes(body)
        return self._body


class _LimitedRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def limited(request: Request):
            return await handler(_LimitedRequest(request.scope, request.receive))

        return limited


router = APIRouter(route_class=_LimitedRoute)


def _load(db: Session, analysis_id: UUID) -> AnalysisSummary:
    stored = storage.get_analysis(db, analysis_id)
    if stored is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis {analysis_id} not found",
        )
    return storage.model_to_summary(stored)


# Handlers are plain `def` so FastAPI runs parsing and database work in a threadpool.


@router.post("/import", response_model=ImportResponse, status_code=status.HTTP_201_CREATED)
def import_listening_history(
    request: ImportRequest, db: Session = Depends(storage.get_db)
) -> ImportResponse:
    """Parse a CSV or JSON export, analyze it and store the result."""
    # JSON can carry lone surrogates, which cannot be stored or echoed back.
    try:
        payload = request.file_content.encode("utf-8")
        for text in (request.name, request.description):
            (text or "").encode("utf-8")
    except UnicodeEncodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="file_content, name and description must be valid UTF-8",
        ) from exc
    if len(payload) > MAX_UPLOAD_BYTES:
        raise _too_large(MAX_UPLOAD_BYTES)

    try:
        summary, records, ingest_result = import_analysis(
            payload,
            request.file_format,
            source_platform=request.source_platform,
            name=request.name,
            description=request.description,
        )
    except PreprocessingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    storage.save_analysis(db, summary, records)
    return ImportResponse(analysis=summary, ingest_result=ingest_result)


@router.post("/compare", response_model=AnalysisComparison)
def compare(
    request: ComparisonRequest, db: Session = Depends(storage.get_db)
) -> AnalysisComparison:
    """Cosine similarity of two stored analyses over artists, genres and tracks."""
    left = _load(db, request.left_analysis_id)
    right = _load(db, request.right_analysis_id)
    similarity = compare_analyses(
        storage.get_analysis_records(db, left.id),
        storage.get_analysis_records(db, right.id),
        left,
        right,
    )
    return AnalysisComparison(left=left, right=right, similarity=similarity)


@router.delete("/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_analysis(analysis_id: UUID, db: Session = Depends(storage.get_db)) -> None:
    """Permanently delete a stored analysis and its raw records."""
    if not storage.delete_analysis(db, analysis_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis {analysis_id} not found",
        )


@router.get("/{analysis_id}", response_model=AnalysisSummary)
def get_analysis(analysis_id: UUID, db: Session = Depends(storage.get_db)) -> AnalysisSummary:
    """Return a stored analysis."""
    return _load(db, analysis_id)


@router.get("/{analysis_id}/recommendations", response_model=RecommendationsResponse)
def recommendations(analysis_id: UUID, db: Session = Depends(storage.get_db)) -> RecommendationsResponse:
    """Return deterministic history and genre-trend recommendations."""
    summary = _load(db, analysis_id)
    return build_recommendations(summary, storage.get_analysis_records(db, analysis_id))


@router.get("/{analysis_id}/export", response_model=ExportResponse)
def export_analysis(analysis_id: UUID, db: Session = Depends(storage.get_db)) -> ExportResponse:
    """Return a stored analysis with its full profile vector."""
    summary = _load(db, analysis_id)
    return build_export(summary, storage.get_analysis_records(db, analysis_id))
