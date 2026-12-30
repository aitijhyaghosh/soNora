"""Unsupervised profile modeling utilities for SoNora.

Cluster labels in this module are data-derived patterns. They are not
personality types, diagnoses, or fixed user identities.
"""

from dataclasses import dataclass
from datetime import timezone
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from backend.app.ml.metrics import diversity_report, listening_stats, music_dna
from backend.app.schemas.listening_history import ListeningHistoryRecord


def _utc_timestamp(timestamp):
    """Match metrics.py: naive timestamps are UTC, aware values are converted."""
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=timezone.utc)
    return timestamp.astimezone(timezone.utc)

ArrayLike = Union[np.ndarray, Sequence[float]]


def _key(value: Optional[str]) -> str:
    return " ".join((value or "").split()).lower()


def _record_keys(record: ListeningHistoryRecord) -> Tuple[str, str, Optional[str]]:
    return (
        _key(record.artist_name),
        _key(record.track_title),
        _key(record.genre) if _key(record.genre) else None,
    )


@dataclass(frozen=True)
class ProfileVector:
    """One profile's vector and its named feature blocks."""

    vector: np.ndarray
    feature_names: Tuple[str, ...]
    scalar_features: Mapping[str, float]
    frequency_vectors: Mapping[str, np.ndarray]
    vocabularies: Mapping[str, Tuple[str, ...]]
    plays: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "vector", np.asarray(self.vector, dtype=float))


@dataclass(frozen=True)
class ScaledProfileVectors:
    """Profile matrix after feature scaling."""

    matrix: np.ndarray
    feature_names: Tuple[str, ...]
    scaler: StandardScaler


@dataclass(frozen=True)
class ClusterResult:
    """K-Means output. Labels describe data-derived patterns only."""

    labels: np.ndarray
    centers: np.ndarray
    n_clusters: int
    random_state: int
    pattern_label: str = "data-derived cluster pattern, not a personality type"


@dataclass(frozen=True)
class ClusterMetric:
    n_clusters: int
    inertia: float
    silhouette: Optional[float]
    status: str = "ok"
    reason: Optional[str] = None


@dataclass(frozen=True)
class ProfileVocabularies:
    artists: Tuple[str, ...] = ()
    genres: Tuple[str, ...] = ()
    tracks: Tuple[str, ...] = ()


def build_vocabularies(
    profiles: Iterable[Iterable[ListeningHistoryRecord]],
) -> ProfileVocabularies:
    """Build deterministic shared vocabularies from one or more profiles."""
    artists, genres, tracks = set(), set(), set()
    for records in profiles:
        for record in records:
            artist, track, genre = _record_keys(record)
            artists.add(artist)
            tracks.add(f"{artist}::{track}")
            if genre is not None:
                genres.add(genre)
    return ProfileVocabularies(
        artists=tuple(sorted(artists)),
        genres=tuple(sorted(genres)),
        tracks=tuple(sorted(tracks)),
    )


def _coerce_vocabularies(
    vocabularies: Optional[Union[ProfileVocabularies, Mapping[str, Sequence[str]]]],
) -> ProfileVocabularies:
    if vocabularies is None:
        return ProfileVocabularies()
    if isinstance(vocabularies, ProfileVocabularies):
        return vocabularies
    return ProfileVocabularies(
        artists=tuple(vocabularies.get("artists", ())),
        genres=tuple(vocabularies.get("genres", ())),
        tracks=tuple(vocabularies.get("tracks", ())),
    )


def _frequency(records: Sequence[ListeningHistoryRecord], block: str, vocab: Tuple[str, ...]) -> np.ndarray:
    counts = {value: 0 for value in vocab}
    for record in records:
        artist, track, genre = _record_keys(record)
        value = {"artists": artist, "tracks": f"{artist}::{track}", "genres": genre}.get(block)
        if value in counts:
            counts[value] += 1
    total = len(records)
    return np.asarray(
        [counts[value] / total for value in vocab] if total else [0.0] * len(vocab),
        dtype=float,
    )


def _dna_value(dna, name: str) -> float:
    dimension = dna.dimensions[name]
    return float(dimension.score or 0.0) / 100.0


def build_profile_vector(
    records: Iterable[ListeningHistoryRecord],
    vocabularies: Optional[Union[ProfileVocabularies, Mapping[str, Sequence[str]]]] = None,
    include_frequency_vectors: bool = True,
) -> ProfileVector:
    """Build a numeric listening-profile vector.

    Scalar features include play count, known-duration totals/statistics,
    active-day cadence, unique-category counts, entropy indicators, and Music
    DNA dimensions. Frequency blocks contain play-share vectors for artists,
    known genres, and artist/track identities. Pass shared vocabularies when
    comparing or clustering multiple profiles; otherwise each profile's
    vocabulary is inferred from itself.
    """
    rows = list(records)
    supplied = _coerce_vocabularies(vocabularies)
    if vocabularies is None:
        supplied = build_vocabularies([rows])
    stats = listening_stats(rows)
    diversity = diversity_report(rows)
    dna = music_dna(rows)
    duration_values = [r.duration_ms for r in rows if r.duration_ms is not None]
    span_days = (
        (stats.last_play.date() - stats.first_play.date()).days + 1
        if stats.first_play and stats.last_play else 0
    )
    active_days = sum(1 for count in stats.plays_by_weekday.values() if count > 0)
    # DNA is intentionally also represented as normalized indicators, making
    # the modeled features easy to inspect and interpret.
    scalar: Dict[str, float] = {
        "play_count": float(stats.total_plays),
        "known_duration_share": (len(duration_values) / len(rows)) if rows else 0.0,
        "total_duration_hours": stats.total_listening_ms / 3_600_000.0,
        "mean_duration_seconds": (stats.average_duration_ms or 0.0) / 1000.0,
        "median_duration_seconds": (float(np.median(duration_values)) / 1000.0) if duration_values else 0.0,
        "active_days": float(len(set(_utc_timestamp(r.timestamp).date() for r in rows))),
        "active_day_ratio_weekday_bins": active_days / 7.0,
        "plays_per_active_day": (len(rows) / len(set(_utc_timestamp(r.timestamp).date() for r in rows))) if rows else 0.0,
        "span_days": float(span_days),
        "plays_per_span_day": len(rows) / span_days if span_days else 0.0,
        "unique_artists": float(stats.unique_artists),
        "unique_tracks": float(stats.unique_tracks),
        "artist_entropy_normalized": diversity.artists.normalized or 0.0,
        "genre_entropy_normalized": diversity.genres.normalized or 0.0,
        "unknown_genre_share": diversity.unknown_genre_share or 0.0,
    }
    for dimension in ("discovery", "loyalty", "diversity", "consistency", "exploration"):
        scalar[f"dna_{dimension}"] = _dna_value(dna, dimension)

    frequency_vectors: Dict[str, np.ndarray] = {}
    blocks = ("artists", "genres", "tracks")
    if include_frequency_vectors:
        for block in blocks:
            frequency_vectors[block] = _frequency(rows, block, getattr(supplied, block))

    names = list(scalar)
    values = [scalar[name] for name in names]
    for block in blocks:
        if include_frequency_vectors:
            names.extend(f"{block}:{value}" for value in getattr(supplied, block))
            values.extend(frequency_vectors[block].tolist())
    return ProfileVector(
        vector=np.asarray(values, dtype=float),
        feature_names=tuple(names),
        scalar_features=scalar,
        frequency_vectors=frequency_vectors,
        vocabularies={
            "artists": supplied.artists,
            "genres": supplied.genres,
            "tracks": supplied.tracks,
        },
        plays=len(rows),
    )


def scale_profile_vectors(
    vectors: Union[Sequence[ProfileVector], np.ndarray],
    scaler: Optional[StandardScaler] = None,
) -> ScaledProfileVectors:
    """Standardize a compatible set of profile vectors column-wise.

    A fitted scaler can be supplied to transform a later profile set. At least
    one row and one feature are required; callers should use shared
    vocabularies before building vectors so columns have the same meanings.
    """
    if isinstance(vectors, np.ndarray):
        matrix = np.asarray(vectors, dtype=float)
        names = tuple(f"feature_{i}" for i in range(matrix.shape[1])) if matrix.ndim == 2 else ()
    else:
        vector_list = list(vectors)
        if not vector_list:
            raise ValueError("at least one profile vector is required")
        names = vector_list[0].feature_names
        matrix = np.vstack([profile.vector for profile in vector_list])
        if any(profile.feature_names != names for profile in vector_list):
            raise ValueError("all profile vectors must use identical feature names")
    if matrix.ndim != 2 or matrix.shape[0] == 0 or matrix.shape[1] == 0:
        raise ValueError("vectors must be a non-empty 2D matrix")
    fitted = scaler or StandardScaler()
    transformed = fitted.fit_transform(matrix) if scaler is None else fitted.transform(matrix)
    return ScaledProfileVectors(np.asarray(transformed, dtype=float), names, fitted)


def _matrix(data: Union[np.ndarray, Sequence[ProfileVector], Sequence[Sequence[float]]]) -> np.ndarray:
    if isinstance(data, np.ndarray):
        matrix = np.asarray(data, dtype=float)
    else:
        values = list(data)
        if not values:
            return np.empty((0, 0), dtype=float)
        if isinstance(values[0], ProfileVector):
            names = values[0].feature_names
            if any(v.feature_names != names for v in values):
                raise ValueError("all profile vectors must use identical feature names")
            matrix = np.vstack([v.vector for v in values])
        else:
            matrix = np.asarray(values, dtype=float)
    if matrix.ndim != 2 or not np.isfinite(matrix).all():
        raise ValueError("data must be a finite 2D numeric matrix")
    return matrix


def cluster_profiles(
    data: Union[np.ndarray, Sequence[ProfileVector], Sequence[Sequence[float]]],
    n_clusters: int,
    random_state: int = 42,
    min_samples: int = 3,
    n_init: int = 10,
) -> ClusterResult:
    """Cluster profiles with deterministic K-Means and explicit sample guards."""
    matrix = _matrix(data)
    if min_samples < 1:
        raise ValueError("min_samples must be >= 1")
    if matrix.shape[0] < min_samples:
        raise ValueError(f"at least {min_samples} samples are required; got {matrix.shape[0]}")
    if n_clusters < 2:
        raise ValueError("n_clusters must be at least 2")
    if n_clusters > matrix.shape[0]:
        raise ValueError("n_clusters cannot exceed the number of samples")
    model = KMeans(n_clusters=n_clusters, random_state=random_state, n_init=n_init)
    labels = model.fit_predict(matrix)
    return ClusterResult(labels=labels, centers=model.cluster_centers_, n_clusters=n_clusters, random_state=random_state)


def clustering_helper_metrics(
    data: Union[np.ndarray, Sequence[ProfileVector], Sequence[Sequence[float]]],
    k_values: Iterable[int],
    random_state: int = 42,
    min_samples: int = 3,
    n_init: int = 10,
) -> List[ClusterMetric]:
    """Return elbow inertia and silhouette metrics for candidate cluster counts.

    Invalid candidates are returned as ``status='insufficient_data'`` rather
    than silently producing misleading metrics. Silhouette needs at least two
    realized labels, so degenerate K-Means results are also marked unavailable.
    """
    matrix = _matrix(data)
    results: List[ClusterMetric] = []
    for k in k_values:
        if matrix.shape[0] < min_samples:
            results.append(ClusterMetric(k, float("nan"), None, "insufficient_data", f"needs at least {min_samples} samples"))
            continue
        if k < 2 or k > matrix.shape[0]:
            results.append(ClusterMetric(k, float("nan"), None, "insufficient_data", "k must be between 2 and the sample count"))
            continue
        model = KMeans(n_clusters=k, random_state=random_state, n_init=n_init)
        labels = model.fit_predict(matrix)
        silhouette = None
        reason = None
        if len(set(labels)) < 2 or len(set(labels)) >= matrix.shape[0]:
            reason = "silhouette unavailable because at least two non-singleton clusters are required"
        else:
            silhouette = float(silhouette_score(matrix, labels))
        results.append(ClusterMetric(k, float(model.inertia_), silhouette, "ok", reason))
    return results

# Common shorter alias.
elbow_silhouette_metrics = clustering_helper_metrics


def cosine_similarity(left: ArrayLike, right: ArrayLike) -> float:
    """Return cosine similarity, or 0.0 when vectors are empty or zero-norm."""
    a = np.asarray(left, dtype=float).reshape(-1)
    b = np.asarray(right, dtype=float).reshape(-1)
    if a.size == 0 or b.size == 0:
        return 0.0
    if a.size != b.size:
        raise ValueError("vectors must have the same length")
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("vectors must contain finite values")
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denominator == 0.0:
        return 0.0
    return float(np.dot(a, b) / denominator)


def profile_cosine_similarity(
    left: ProfileVector,
    right: ProfileVector,
    dimension: str = "artist",
) -> float:
    """Compare artist, genre, or track frequency vectors from two profiles."""
    aliases = {"artist": "artists", "genre": "genres", "track": "tracks"}
    block = aliases.get(dimension.lower(), dimension.lower())
    if block not in ("artists", "genres", "tracks"):
        raise ValueError("dimension must be artist, genre, or track")
    left_vocab = tuple(left.vocabularies.get(block, ()))
    right_vocab = tuple(right.vocabularies.get(block, ()))
    left_map = dict(zip(left_vocab, left.frequency_vectors.get(block, np.array([]))))
    right_map = dict(zip(right_vocab, right.frequency_vectors.get(block, np.array([]))))
    vocabulary = sorted(set(left_map) | set(right_map))
    return cosine_similarity(
        np.asarray([left_map.get(value, 0.0) for value in vocabulary]),
        np.asarray([right_map.get(value, 0.0) for value in vocabulary]),
    )


__all__ = [
    "ClusterMetric", "ClusterResult", "ProfileVector", "ProfileVocabularies",
    "ScaledProfileVectors", "build_profile_vector", "build_vocabularies",
    "cluster_profiles", "clustering_helper_metrics", "cosine_similarity",
    "elbow_silhouette_metrics", "profile_cosine_similarity",
    "scale_profile_vectors",
]
