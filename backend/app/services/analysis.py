"""Analysis pipeline service."""

from typing import List, Optional, Union
from uuid import UUID

from backend.app.ml import (
    build_profile_vector,
    build_vocabularies,
    diversity_report,
    listening_stats,
    music_dna,
    profile_cosine_similarity,
)
from backend.app.ml.models import ProfileVector, ProfileVocabularies
from backend.app.schemas.analysis import (
    AnalysisSummary,
    ExportResponse,
    ProfileVectorExport,
    SimilarityScores,
)
from backend.app.schemas.listening_history import ListeningHistoryRecord
from backend.app.services.preprocessor import PreprocessingError, preprocess
from backend.app.services.recommendations import build_recommendations


def run_analysis_pipeline(
    records: List[ListeningHistoryRecord],
    name: Optional[str] = None,
    description: Optional[str] = None,
) -> AnalysisSummary:
    """Run the full analysis pipeline on listening records."""
    # Compute all metrics
    stats = listening_stats(records)
    diversity = diversity_report(records)
    dna = music_dna(records)

    # Build profile vector with vocabularies from just this profile
    vocabularies = build_vocabularies([records])
    profile = build_profile_vector(records, vocabularies)

    # Create summary
    summary = AnalysisSummary(
        name=name,
        description=description,
        plays_used=len(records),
        window_start=stats.first_play,
        window_end=stats.last_play,
        listening_stats=stats,
        diversity_report=diversity,
        music_dna=dna,
        profile_vector_summary={
            "vector_length": len(profile.vector),
            "scalar_features_count": len(profile.scalar_features),
            "vocabulary_sizes": {
                "artists": len(vocabularies.artists),
                "genres": len(vocabularies.genres),
                "tracks": len(vocabularies.tracks),
            },
        },
    )

    return summary


def import_analysis(
    file_content: Union[str, bytes],
    file_format: str,
    source_platform: Optional[str] = None,
    name: Optional[str] = None,
    description: Optional[str] = None,
) -> tuple[AnalysisSummary, List[ListeningHistoryRecord], dict]:
    """Import and analyze a file."""
    # Preprocess the file
    ingest_result = preprocess(file_content, file_format, source_platform=source_platform)

    if not ingest_result.records:
        raise PreprocessingError("No valid records found in file")

    # Run analysis pipeline
    summary = run_analysis_pipeline(ingest_result.records, name, description)

    return summary, ingest_result.records, ingest_result.model_dump()


def compare_analyses(
    left_records: List[ListeningHistoryRecord],
    right_records: List[ListeningHistoryRecord],
    left_summary: AnalysisSummary,
    right_summary: AnalysisSummary,
) -> SimilarityScores:
    """Compare two analyses using cosine similarity."""
    # Build shared vocabularies for comparison
    vocabularies = build_vocabularies([left_records, right_records])

    # Build profile vectors with shared vocabularies
    left_profile = build_profile_vector(left_records, vocabularies)
    right_profile = build_profile_vector(right_records, vocabularies)

    # Calculate similarities
    # Floating-point error can push identical profiles to 1.0000000000000002,
    # which SimilarityScores rejects, so cap at 1.
    return SimilarityScores(
        **{
            block: min(1.0, profile_cosine_similarity(left_profile, right_profile, block))
            for block in ("artist", "genre", "track")
        }
    )


def build_export(
    summary: AnalysisSummary,
    records: List[ListeningHistoryRecord],
) -> ExportResponse:
    """Combine stored results with the profile vector rebuilt from stored records."""
    vocabularies = build_vocabularies([records])
    profile = build_profile_vector(records, vocabularies)
    recommendations = build_recommendations(summary, records)
    recap = {
        "recommendations": {
            "history_analytics": [item.model_dump(mode="json") for item in recommendations.history_analytics],
            "new_genre_trends": [item.model_dump(mode="json") for item in recommendations.new_genre_trends],
        }
    }

    return ExportResponse(
        analysis=summary,
        listening_stats=summary.listening_stats,
        diversity_report=summary.diversity_report,
        music_dna=summary.music_dna,
        profile_vector=ProfileVectorExport(
            vector=profile.vector.tolist(),
            feature_names=list(profile.feature_names),
            scalar_features=dict(profile.scalar_features),
            frequency_vectors={k: v.tolist() for k, v in profile.frequency_vectors.items()},
            vocabularies={k: list(v) for k, v in profile.vocabularies.items()},
            plays=profile.plays,
        ),
        profile_vocabularies=vocabularies,
        recap=recap,
    )
