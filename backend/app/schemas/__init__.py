from datetime import datetime

from pydantic import BaseModel, Field

from backend.app.schemas.listening_history import ListeningHistoryRecord


class ListeningHistoryBatch(BaseModel):
    """Batch of listening history records."""

    records: list[ListeningHistoryRecord]


class HealthCheck(BaseModel):
    """Health check response."""

    status: str = "healthy"
    timestamp: datetime = Field(default_factory=datetime.utcnow)


__all__ = ["ListeningHistoryRecord", "ListeningHistoryBatch", "HealthCheck"]
