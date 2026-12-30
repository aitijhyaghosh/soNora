"""Stable API shapes for deterministic listening recommendations."""
from typing import List, Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field

RecommendationKind = Literal["history_analytics", "new_genre_trend"]

class Recommendation(BaseModel):
    id: str
    kind: RecommendationKind
    title: str
    reason: str
    novelty_label: str = Field(..., description="Why this is familiar, exploratory, or novel")
    evidence: List[str] = Field(default_factory=list)
    genre: Optional[str] = None

class RecommendationsResponse(BaseModel):
    analysis_id: UUID
    history_analytics: List[Recommendation]
    new_genre_trends: List[Recommendation]
