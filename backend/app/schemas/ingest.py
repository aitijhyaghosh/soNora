"""Response models for listening-history file ingestion."""

from typing import List, Literal

from pydantic import BaseModel, Field

from backend.app.schemas.listening_history import ListeningHistoryRecord


class RowIssue(BaseModel):
    """A row that was rejected, with a reason code. Raw values are not included."""

    row: int = Field(..., description="1-based data row number, excluding any CSV header")
    reason: str = Field(..., description="Machine-readable reason code")


class ModifiedRow(BaseModel):
    """An accepted row whose values were changed during normalization."""

    row: int
    changes: List[str]


class LikelyDuplicate(BaseModel):
    """A row held out of `records` because it repeats an earlier play."""

    row: int
    duplicate_of_row: int
    seconds_apart: float
    record: ListeningHistoryRecord


class IngestAudit(BaseModel):
    source_format: Literal["csv", "json"]
    duplicate_window_seconds: int
    total_rows: int
    accepted_rows: int
    exact_duplicates_dropped: int
    likely_duplicates_flagged: int
    rejected_rows: int
    modified_rows: int
    rejections: List[RowIssue]
    modified: List[ModifiedRow]


class IngestResult(BaseModel):
    records: List[ListeningHistoryRecord]
    likely_duplicates: List[LikelyDuplicate]
    audit: IngestAudit
