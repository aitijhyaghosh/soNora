"""Analysis result schemas for API responses."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from backend.app.ml.metrics import (
    DiversityReport,
    ListeningStats,
    MusicDNA,
)
from backend.app.ml.models import ProfileVocabularies


class AnalysisSummary(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: Optional[str] = None
    description: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    plays_used: int = Field(..., ge=0)
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None
    listening_stats: ListeningStats
    diversity_report: DiversityReport
    music_dna: MusicDNA
    profile_vector_summary: Dict[str, Any] = Field(default_factory=dict)


class ComparisonRequest(BaseModel):
    left_analysis_id: UUID
    right_analysis_id: UUID


class SimilarityScores(BaseModel):
    artist: float = Field(..., ge=0, le=1)
    genre: float = Field(..., ge=0, le=1)
    track: float = Field(..., ge=0, le=1)


class AnalysisComparison(BaseModel):
    left: AnalysisSummary
    right: AnalysisSummary
    similarity: SimilarityScores
    compared_at: datetime = Field(default_factory=datetime.utcnow)


class ImportRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    file_format: str = Field(..., pattern="^(csv|json)$")
    file_content: str
    source_platform: Optional[str] = None


class ImportResponse(BaseModel):
    analysis: AnalysisSummary
    ingest_result: Any  # This will be the full IngestResult from preprocessor
    status: str = "success"
    message: Optional[str] = None


class ProfileVectorExport(BaseModel):
    """JSON form of ml.models.ProfileVector, with arrays as lists."""

    vector: List[float]
    feature_names: List[str]
    scalar_features: Dict[str, float]
    frequency_vectors: Dict[str, List[float]]
    vocabularies: Dict[str, List[str]]
    plays: int


class ExportResponse(BaseModel):
    analysis: AnalysisSummary
    # Full computational results
    listening_stats: ListeningStats
    diversity_report: DiversityReport
    music_dna: MusicDNA
    profile_vector: ProfileVectorExport
    profile_vocabularies: ProfileVocabularies
    # Recap payload hook
    recap: Dict[str, Any] = Field(default_factory=dict)
    exported_at: datetime = Field(default_factory=datetime.utcnow)


class ErrorResponse(BaseModel):
    detail: str
    code: Optional[str] = None
    field: Optional[str] = None