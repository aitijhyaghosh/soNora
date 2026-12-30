"""Tests for unsupervised listening-profile models."""

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from backend.app.ml.models import (
    ProfileVocabularies,
    build_profile_vector,
    build_vocabularies,
    cluster_profiles,
    clustering_helper_metrics,
    cosine_similarity,
    profile_cosine_similarity,
    scale_profile_vectors,
)
from backend.app.schemas.listening_history import ListeningHistoryRecord


def record(i, artist="Artist A", genre="Rock", track=None, duration=180000):
    return ListeningHistoryRecord(
        track_title=track or f"Track {i}", artist_name=artist,
        timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(days=i),
        duration_ms=duration, genre=genre, source_platform="Spotify",
    )


def test_build_profile_vector_contains_named_scalar_and_frequency_features():
    rows = [record(0), record(1, artist="Artist B", genre="Jazz"), record(2, duration=None)]
    vocab = build_vocabularies([rows])
    profile = build_profile_vector(rows, vocab)
    assert profile.plays == 3
    assert profile.vector.ndim == 1
    assert profile.scalar_features["play_count"] == 3
    assert profile.scalar_features["known_duration_share"] == pytest.approx(2 / 3)
    assert profile.scalar_features["total_duration_hours"] == pytest.approx(360000 / 3_600_000)
    assert len(profile.frequency_vectors["artists"]) == 2
    assert sum(profile.frequency_vectors["artists"]) == pytest.approx(1.0)
    assert any(name == "dna_diversity" for name in profile.feature_names)


def test_shared_vocabularies_make_vectors_comparable():
    left = [record(0, artist="A", genre="Rock", track="One")]
    right = [record(0, artist="B", genre="Jazz", track="Two")]
    vocab = build_vocabularies([left, right])
    a = build_profile_vector(left, vocab)
    b = build_profile_vector(right, vocab)
    assert a.feature_names == b.feature_names
    assert a.vector.shape == b.vector.shape


def test_empty_profile_is_safe():
    profile = build_profile_vector([])
    assert profile.plays == 0
    assert profile.vector.size > 0
    assert np.isfinite(profile.vector).all()
    assert profile.scalar_features["total_duration_hours"] == 0


def test_scaling_returns_zero_mean_columns_and_reuses_fitted_scaler():
    rows = [[1, 10], [2, 20], [3, 30]]
    scaled = scale_profile_vectors(np.asarray(rows, dtype=float))
    assert np.allclose(scaled.matrix.mean(axis=0), 0.0)
    later = scale_profile_vectors(np.asarray([[4, 40]], dtype=float), scaler=scaled.scaler)
    assert later.matrix.shape == (1, 2)
    assert later.feature_names == ("feature_0", "feature_1")


def test_scaling_requires_nonempty_profiles_and_matching_features():
    with pytest.raises(ValueError):
        scale_profile_vectors([])
    a = build_profile_vector([record(0)])
    b = build_profile_vector([record(0, artist="B")])
    # Their inferred vocabularies differ, so their feature columns do not mean the same thing.
    with pytest.raises(ValueError):
        scale_profile_vectors([a, b])


def test_kmeans_is_deterministic_and_labels_are_pattern_outputs():
    matrix = np.asarray([[0, 0], [0, 1], [10, 10], [10, 11]], dtype=float)
    first = cluster_profiles(matrix, 2, random_state=7, min_samples=4)
    second = cluster_profiles(matrix, 2, random_state=7, min_samples=4)
    assert np.array_equal(first.labels, second.labels)
    assert np.allclose(first.centers, second.centers)
    assert "data-derived" in first.pattern_label
    assert "personality" in first.pattern_label


def test_kmeans_guards_sample_and_cluster_counts():
    with pytest.raises(ValueError, match="at least 3"):
        cluster_profiles([[0, 0], [1, 1]], 2)
    with pytest.raises(ValueError, match="at least 2"):
        cluster_profiles([[0, 0], [1, 1], [2, 2]], 1)
    with pytest.raises(ValueError, match="exceed"):
        cluster_profiles([[0, 0], [1, 1]], 3, min_samples=2)


def test_elbow_and_silhouette_metrics_report_candidates():
    matrix = np.asarray([[0, 0], [0, 1], [10, 10], [10, 11]], dtype=float)
    results = clustering_helper_metrics(matrix, [1, 2, 5], min_samples=4)
    assert [r.n_clusters for r in results] == [1, 2, 5]
    assert results[0].status == "insufficient_data"
    assert results[1].status == "ok"
    assert results[1].inertia >= 0
    assert results[1].silhouette is not None
    assert results[2].status == "insufficient_data"


def test_clustering_helper_marks_insufficient_sample_sets():
    result = clustering_helper_metrics([[1, 2]], [2], min_samples=3)[0]
    assert result.status == "insufficient_data"
    assert result.silhouette is None


def test_cosine_similarity_handles_empty_zero_and_identical_vectors():
    assert cosine_similarity([], []) == 0.0
    assert cosine_similarity([0, 0], [1, 2]) == 0.0
    assert cosine_similarity([1, 2], [1, 2]) == pytest.approx(1.0)
    assert cosine_similarity([1, 0], [0, 1]) == pytest.approx(0.0)
    with pytest.raises(ValueError):
        cosine_similarity([1], [1, 2])


def test_profile_cosine_similarity_aligns_different_vocabularies():
    left = [record(0, artist="A", genre="Rock", track="One"), record(1, artist="A", genre="Rock", track="One")]
    right = [record(0, artist="A", genre="Jazz", track="One"), record(1, artist="B", genre="Rock", track="Two")]
    vocab = build_vocabularies([left, right])
    a = build_profile_vector(left, vocab)
    b = build_profile_vector(right, vocab)
    assert profile_cosine_similarity(a, b, "artist") == pytest.approx(1 / np.sqrt(2))
    assert 0 <= profile_cosine_similarity(a, b, "genre") <= 1
    assert 0 <= profile_cosine_similarity(a, b, "track") <= 1


def test_profile_cosine_similarity_empty_vectors_are_safe():
    vocab = ProfileVocabularies(artists=("a",), genres=(), tracks=())
    a = build_profile_vector([], vocab)
    b = build_profile_vector([], vocab)
    assert profile_cosine_similarity(a, b, "genre") == 0.0
    with pytest.raises(ValueError):
        profile_cosine_similarity(a, b, "album")
