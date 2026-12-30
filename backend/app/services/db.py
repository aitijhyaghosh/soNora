"""SQLAlchemy persistence for analysis results."""

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Type, TypeVar
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.schemas.analysis import AnalysisSummary
from backend.app.schemas.listening_history import ListeningHistoryRecord

Base = declarative_base()
SessionLocal = None
engine = None

ModelType = TypeVar("ModelType", bound=Base)


def _encode_json(data: Any) -> str:
    """Encode to JSON with UUID and datetime handling."""
    return json.dumps(data, default=str)


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """SQLite drops time zones. Play timestamps are stored in UTC, so restore it."""
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=timezone.utc)


class AnalysisModel(Base):
    __tablename__ = "analyses"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    plays_used = Column(Integer, nullable=False)
    window_start = Column(DateTime, nullable=True)
    window_end = Column(DateTime, nullable=True)
    # Store full serialized results
    listening_stats = Column(JSON, nullable=False)
    diversity_report = Column(JSON, nullable=False)
    music_dna = Column(JSON, nullable=False)
    profile_vector_summary = Column(JSON, nullable=False)
    # Store raw records for reproducibility
    raw_records = Column(JSON, nullable=False)


def get_db() -> Session:
    """Get database session."""
    if SessionLocal is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(database_url: Optional[str] = None, echo: bool = False) -> None:
    """Initialize database engine and session."""
    global engine, SessionLocal

    if database_url:
        if database_url.startswith("sqlite"):
            engine = create_engine(
                database_url,
                connect_args={"check_same_thread": False},
                echo=echo,
                poolclass=StaticPool if ":memory:" in database_url else None,
            )
        else:
            engine = create_engine(database_url, echo=echo)
    else:
        # Default SQLite for development
        engine = create_engine(
            "sqlite:///./sonora.db",
            connect_args={"check_same_thread": False},
            echo=echo,
        )

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def save_analysis(
    db: Session,
    summary: AnalysisSummary,
    records: List[ListeningHistoryRecord],
) -> AnalysisModel:
    """Save analysis to database."""
    try:
        # Convert records to dict list
        records_data = [record.model_dump(mode="json") for record in records]
        results = summary.model_dump(mode="json")

        analysis = AnalysisModel(
            id=str(summary.id),
            name=summary.name,
            description=summary.description,
            created_at=summary.created_at,
            plays_used=summary.plays_used,
            window_start=summary.window_start,
            window_end=summary.window_end,
            listening_stats=results["listening_stats"],
            diversity_report=results["diversity_report"],
            music_dna=results["music_dna"],
            profile_vector_summary=results["profile_vector_summary"],
            raw_records=records_data,
        )

        db.add(analysis)
        db.commit()
        db.refresh(analysis)
        return analysis

    except SQLAlchemyError as e:
        db.rollback()
        raise RuntimeError(f"Failed to save analysis: {str(e)}") from e


def get_analysis(db: Session, analysis_id: UUID) -> Optional[AnalysisModel]:
    """Retrieve analysis by ID."""
    try:
        return db.query(AnalysisModel).filter(AnalysisModel.id == str(analysis_id)).first()
    except SQLAlchemyError as e:
        raise RuntimeError(f"Failed to retrieve analysis: {str(e)}") from e


def get_all_analyses(
    db: Session,
    skip: int = 0,
    limit: int = 100,
) -> List[AnalysisModel]:
    """Retrieve all analyses with pagination."""
    try:
        return db.query(AnalysisModel).offset(skip).limit(limit).all()
    except SQLAlchemyError as e:
        raise RuntimeError(f"Failed to retrieve analyses: {str(e)}") from e


def delete_analysis(db: Session, analysis_id: UUID) -> bool:
    """Delete analysis by ID."""
    try:
        analysis = get_analysis(db, analysis_id)
        if not analysis:
            return False

        db.delete(analysis)
        db.commit()
        return True

    except SQLAlchemyError as e:
        db.rollback()
        raise RuntimeError(f"Failed to delete analysis: {str(e)}") from e


def model_to_summary(analysis: AnalysisModel) -> AnalysisSummary:
    """Convert database model to AnalysisSummary."""
    return AnalysisSummary(
        id=UUID(analysis.id),
        name=analysis.name,
        description=analysis.description,
        created_at=analysis.created_at,
        plays_used=analysis.plays_used,
        window_start=_as_utc(analysis.window_start),
        window_end=_as_utc(analysis.window_end),
        listening_stats=analysis.listening_stats,
        diversity_report=analysis.diversity_report,
        music_dna=analysis.music_dna,
        profile_vector_summary=analysis.profile_vector_summary,
    )


def get_analysis_records(db: Session, analysis_id: UUID) -> List[ListeningHistoryRecord]:
    """Retrieve raw records for an analysis."""
    analysis = get_analysis(db, analysis_id)
    if not analysis:
        raise ValueError(f"Analysis {analysis_id} not found")

    return [ListeningHistoryRecord(**record) for record in analysis.raw_records]