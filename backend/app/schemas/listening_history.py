"""Canonical listening-history record schema (Pydantic v2)."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ListeningHistoryRecord(BaseModel):
    """One play event in a user's listening history."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "track_title": "Bohemian Rhapsody",
                "artist_name": "Queen",
                "timestamp": "2024-01-15T14:30:00Z",
                "duration_ms": 354000,
                "album_or_track_id": "track_12345",
                "genre": "Rock",
                "source_platform": "Spotify",
            }
        }
    )

    track_title: str = Field(..., min_length=1, description="Name of the track")
    artist_name: str = Field(..., min_length=1, description="Name of the artist")
    timestamp: datetime = Field(..., description="When the track was played")
    duration_ms: Optional[int] = Field(
        None, ge=0, description="Duration in milliseconds"
    )
    album_or_track_id: Optional[str] = Field(
        None, description="Album or track identifier"
    )
    genre: Optional[str] = Field(None, description="Music genre")
    source_platform: str = Field(
        ..., min_length=1, description="Platform where the track was played"
    )

    @field_validator("track_title", "artist_name", "source_platform")
    @classmethod
    def strip_whitespace(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be blank")
        return stripped
