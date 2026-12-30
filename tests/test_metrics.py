"""Tests for backend.app.ml.metrics."""

import math
from datetime import date, datetime, timedelta

import pytest

from backend.app.ml import metrics
from backend.app.ml.metrics import (
    DIMENSION_FEATURES,
    STATUS_INSUFFICIENT,
    STATUS_OK,
    compute_streaks,
    diversity_report,
    listening_stats,
    music_dna,
    normalized_entropy,
    shannon_entropy,
)
from backend.app.schemas.listening_history import ListeningHistoryRecord


def rec(
    title="Song",
    artist="Artist",
    ts="2024-01-01T12:00:00Z",
    duration=None,
    genre=None,
    platform="Spotify",
):
    return ListeningHistoryRecord(
        track_title=title,
        artist_name=artist,
        timestamp=datetime.fromisoformat(ts.replace("Z", "+00:00")),
        duration_ms=duration,
        genre=genre,
        source_platform=platform,
    )


def daily(start: date, days: int, **kwargs):
    """One play per day at 12:00 UTC."""
    return [
        rec(ts=f"{(start + timedelta(days=i)).isoformat()}T12:00:00Z", **kwargs)
        for i in range(days)
    ]


def varied_history(n=40, days=30):
    """Deterministic history: several artists and tracks, genres on some plays only."""
    start = date(2024, 3, 1)
    artists = ["Alpha", "Bravo", "Charlie", "Delta", "Echo"]
    genres = ["Rock", "Jazz", None, "Pop", None]
    records = []
    for i in range(n):
        day = start + timedelta(days=i % days)
        hour = (i * 5) % 24
        records.append(rec(
            title=f"Track {i % 13}",
            artist=artists[i % len(artists)],
            ts=f"{day.isoformat()}T{hour:02d}:00:00Z",
            duration=200_000 + i * 1000 if i % 3 else None,
            genre=genres[i % len(genres)],
        ))
    return records


# --- entropy bounds -----------------------------------------------------------

def test_uniform_distribution_reaches_ln_k():
    assert shannon_entropy([5, 5, 5, 5]) == pytest.approx(math.log(4))
    assert normalized_entropy([5, 5, 5, 5]) == pytest.approx(1.0)


@pytest.mark.parametrize("counts", [
    [1, 1],
    [9, 1],
    [3, 2, 1],
    [100, 1, 1, 1, 1],
    [1] * 50,
    [7, 0, 0, 2],
])
def test_entropy_stays_within_bounds(counts):
    k = sum(1 for c in counts if c > 0)
    h = shannon_entropy(counts)
    assert 0.0 <= h <= math.log(k) + 1e-12
    norm = normalized_entropy(counts)
    assert 0.0 <= norm <= 1.0


def test_single_category_has_zero_entropy_and_undefined_normalization():
    assert shannon_entropy([7]) == 0.0
    assert normalized_entropy([7]) is None
    assert normalized_entropy([7, 0, 0]) is None


def test_empty_counts_give_zero_entropy():
    assert shannon_entropy([]) == 0.0
    assert shannon_entropy([0, 0]) == 0.0


def test_negative_counts_are_rejected():
    with pytest.raises(ValueError):
        shannon_entropy([3, -1])


def test_fixed_support_normalizes_over_all_bins():
    hours_one_bin = [0] * 24
    hours_one_bin[9] = 10
    assert normalized_entropy(hours_one_bin, support=24) == 0.0
    hours_uniform = [2] * 24
    assert normalized_entropy(hours_uniform, support=24) == pytest.approx(1.0)


def test_hand_computed_entropy_matches_formula():
    expected = -(0.75 * math.log(0.75) + 0.25 * math.log(0.25))
    assert shannon_entropy([3, 1]) == pytest.approx(expected)


# --- missing durations --------------------------------------------------------

def test_missing_durations_are_ignored_not_zeroed():
    records = [
        rec(ts="2024-01-01T10:00:00Z", duration=100_000),
        rec(ts="2024-01-01T11:00:00Z", duration=None),
        rec(ts="2024-01-01T12:00:00Z", duration=None),
        rec(ts="2024-01-01T13:00:00Z", duration=200_000),
    ]
    stats = listening_stats(records)
    assert stats.total_listening_ms == 300_000
    assert stats.plays_with_duration == 2
    assert stats.plays_missing_duration == 2
    # Averages use only the known durations: (100k + 200k) / 2, not / 4.
    assert stats.average_duration_ms == 150_000


def test_all_missing_durations_give_no_average():
    records = daily(date(2024, 1, 1), 3, duration=None)
    stats = listening_stats(records)
    assert stats.total_listening_ms == 0
    assert stats.plays_with_duration == 0
    assert stats.plays_missing_duration == 3
    assert stats.average_duration_ms is None


def test_stored_zero_duration_is_kept_as_a_real_value():
    records = [
        rec(ts="2024-01-01T10:00:00Z", duration=0),
        rec(ts="2024-01-01T11:00:00Z", duration=100_000),
    ]
    stats = listening_stats(records)
    assert stats.plays_with_duration == 2
    assert stats.average_duration_ms == 50_000


# --- unknown genres -----------------------------------------------------------

def test_unknown_genres_are_counted_not_labelled():
    records = [
        rec(ts="2024-01-01T10:00:00Z", genre="Rock"),
        rec(ts="2024-01-01T11:00:00Z", genre=None),
        rec(ts="2024-01-01T12:00:00Z", genre=""),
        rec(ts="2024-01-01T13:00:00Z", genre="   "),
        rec(ts="2024-01-01T14:00:00Z", genre=None),
    ]
    report = diversity_report(records)
    assert report.known_genre_plays == 1
    assert report.unknown_genre_plays == 4
    assert report.unknown_genre_share == pytest.approx(0.8)
    assert report.genres.distinct == 1
    assert report.genres.plays == 1
    assert report.genres.normalized is None   # one known genre: no normalization
    assert report.genres.entropy == 0.0


def test_unknown_genre_never_appears_as_a_genre_category():
    records = [
        rec(ts="2024-01-01T10:00:00Z", genre=None),
        rec(ts="2024-01-01T11:00:00Z", genre="Jazz"),
        rec(ts="2024-01-01T12:00:00Z", genre="Pop"),
    ]
    report = diversity_report(records)
    assert report.genres.distinct == 2
    assert report.genres.plays == 2


def test_genre_labels_match_case_and_whitespace_insensitively():
    records = [
        rec(ts="2024-01-01T10:00:00Z", genre="Rock"),
        rec(ts="2024-01-01T11:00:00Z", genre="  rock "),
    ]
    report = diversity_report(records)
    assert report.genres.distinct == 1
    assert report.known_genre_plays == 2


def test_genre_entropy_bounds_with_mixed_genres():
    records = varied_history()
    report = diversity_report(records)
    assert 0.0 <= report.genres.entropy <= math.log(report.genres.distinct) + 1e-12
    assert 0.0 <= report.genres.normalized <= 1.0
    assert report.known_genre_plays + report.unknown_genre_plays == len(records)


def test_diversity_report_on_empty_input():
    report = diversity_report([])
    assert report.artists.plays == 0
    assert report.artists.normalized is None
    assert report.unknown_genre_share is None


# --- listening statistics -----------------------------------------------------

def test_totals_and_unique_counts_ignore_case_and_whitespace():
    records = [
        rec(title="Song", artist="Artist", ts="2024-01-01T10:00:00Z"),
        rec(title=" song ", artist="ARTIST", ts="2024-01-01T11:00:00Z"),
        rec(title="Other", artist="Artist", ts="2024-01-01T12:00:00Z"),
    ]
    stats = listening_stats(records)
    assert stats.total_plays == 3
    assert stats.unique_tracks == 2
    assert stats.unique_artists == 1
    song = next(t for t in stats.top_tracks if t.track_title.lower() == "song")
    assert song.track_title == "Song"        # first-seen display name
    assert song.artist_name == "Artist"
    assert song.plays == 2


def test_hour_and_weekday_use_utc_after_offset_conversion():
    # 2024-01-01 23:30 at UTC-05:00 is 2024-01-02 04:30 UTC, a Tuesday.
    stats = listening_stats([rec(ts="2024-01-01T23:30:00-05:00")])
    assert stats.plays_by_hour[4] == 1
    assert stats.plays_by_weekday["Tue"] == 1
    assert stats.first_play.tzinfo is not None
    assert stats.first_play.utcoffset().total_seconds() == 0


def test_naive_timestamp_is_read_as_utc():
    naive = ListeningHistoryRecord(
        track_title="Song", artist_name="Artist",
        timestamp=datetime(2024, 1, 1, 9, 0), source_platform="Spotify",
    )
    stats = listening_stats([naive])
    assert stats.plays_by_hour[9] == 1


def test_hour_and_weekday_buckets_cover_every_bucket_and_total():
    records = varied_history()
    stats = listening_stats(records)
    assert sorted(stats.plays_by_hour) == list(range(24))
    assert list(stats.plays_by_weekday) == ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    assert sum(stats.plays_by_hour.values()) == len(records)
    assert sum(stats.plays_by_weekday.values()) == len(records)


def test_month_buckets_include_only_present_months_in_order():
    records = [
        rec(ts="2024-03-05T10:00:00Z"),
        rec(ts="2024-01-09T10:00:00Z"),
        rec(ts="2024-01-20T10:00:00Z"),
    ]
    stats = listening_stats(records)
    assert stats.plays_by_month == {"2024-01": 2, "2024-03": 1}
    assert list(stats.plays_by_month) == ["2024-01", "2024-03"]


def test_top_artist_ties_break_alphabetically():
    records = [
        rec(artist="Zed", ts="2024-01-01T10:00:00Z"),
        rec(artist="Amy", ts="2024-01-01T11:00:00Z"),
        rec(artist="Bob", ts="2024-01-01T12:00:00Z"),
    ]
    stats = listening_stats(records, top_n=2)
    assert [a.artist_name for a in stats.top_artists] == ["Amy", "Bob"]


def test_top_n_limits_rankings():
    stats = listening_stats(varied_history(), top_n=3)
    assert len(stats.top_artists) == 3
    assert len(stats.top_tracks) == 3
    assert [a.plays for a in stats.top_artists] == sorted([a.plays for a in stats.top_artists], reverse=True)


def test_listening_stats_on_empty_input():
    stats = listening_stats([])
    assert stats.total_plays == 0
    assert stats.average_duration_ms is None
    assert stats.longest_streak is None
    assert stats.current_streak.length == 0
    assert stats.top_artists == []


# --- streak math --------------------------------------------------------------

def test_longest_and_current_streak_across_gaps():
    dates = [date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 3),
             date(2024, 1, 5), date(2024, 1, 6), date(2024, 1, 7),
             date(2024, 1, 8), date(2024, 1, 9), date(2024, 1, 12)]
    longest, current = compute_streaks(dates, as_of=date(2024, 1, 12))
    assert longest.length == 5
    assert (longest.start, longest.end) == (date(2024, 1, 5), date(2024, 1, 9))
    assert current.length == 1
    assert (current.start, current.end) == (date(2024, 1, 12), date(2024, 1, 12))


def test_current_streak_counts_back_from_as_of():
    dates = [date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 5), date(2024, 1, 6)]
    _, current = compute_streaks(dates, as_of=date(2024, 1, 3))
    assert current.length == 3
    assert current.start == date(2024, 1, 1)


def test_same_day_plays_count_as_one_active_day():
    dates = [date(2024, 1, 1)] * 5 + [date(2024, 1, 2)]
    longest, current = compute_streaks(dates)
    assert longest.length == 2
    assert current.length == 2


def test_current_streak_is_zero_when_as_of_has_no_play():
    dates = [date(2024, 1, 1), date(2024, 1, 2)]
    longest, current = compute_streaks(dates, as_of=date(2024, 1, 10))
    assert longest.length == 2
    assert current.length == 0
    assert current.start is None and current.end is None


def test_current_streak_defaults_to_latest_play_day():
    dates = [date(2024, 2, 1), date(2024, 2, 2), date(2024, 2, 3)]
    _, current = compute_streaks(dates)
    assert current.length == 3


def test_tied_longest_streaks_return_the_earlier_run():
    dates = [date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 10), date(2024, 1, 11)]
    longest, _ = compute_streaks(dates)
    assert (longest.start, longest.end) == (date(2024, 1, 1), date(2024, 1, 2))


def test_streaks_with_no_plays():
    longest, current = compute_streaks([])
    assert longest is None
    assert current.length == 0


def test_listening_stats_streak_uses_as_of():
    records = daily(date(2024, 1, 1), 4)
    stats = listening_stats(records, as_of=date(2024, 1, 4))
    assert stats.longest_streak.length == 4
    assert stats.current_streak.length == 4


# --- Music DNA: weights and structure -----------------------------------------

def test_base_weights_sum_to_one_for_every_dimension():
    assert set(DIMENSION_FEATURES) == {"discovery", "loyalty", "diversity", "consistency", "exploration"}
    for dim, features in DIMENSION_FEATURES.items():
        assert sum(w for _, w, _ in features) == pytest.approx(1.0), dim


def test_ok_dimensions_have_scores_in_range_and_applied_weights_summing_to_one():
    dna = music_dna(varied_history(n=120, days=60))
    for name, dim in dna.dimensions.items():
        assert dim.status == STATUS_OK, (name, dim.reason)
        assert 0.0 <= dim.score <= 100.0
        applied = [f.applied_weight for f in dim.features if f.available]
        assert sum(applied) == pytest.approx(1.0)
        assert sum(f.contribution for f in dim.features) == pytest.approx(dim.score, abs=0.05)
        assert dim.formula.startswith("score = 100 x (")
        assert dim.window_start == dna.window_start
        assert dim.window_end == dna.window_end


def test_feature_values_are_normalized_to_unit_interval():
    dna = music_dna(varied_history(n=120, days=60))
    for dim in dna.dimensions.values():
        for f in dim.features:
            if f.normalized_value is not None:
                assert 0.0 <= f.normalized_value <= 1.0, f.name


def test_discovery_track_novelty_is_distinct_tracks_over_plays():
    # 20 plays with 10 distinct tracks over 10 days.
    records = []
    for i in range(20):
        records.append(rec(
            title=f"Track {i % 10}", artist="Artist",
            ts=f"2024-01-{i % 10 + 1:02d}T{i:02d}:00:00Z",
        ))
    dna = music_dna(records)
    novelty = next(f for f in dna.dimensions["discovery"].features if f.name == "track_novelty")
    assert novelty.raw_value == pytest.approx(0.5)
    assert novelty.normalized_value == pytest.approx(0.5)


def test_loyalty_top_artist_share_is_exact():
    records = [rec(artist="Main", title=f"T{i}", ts=f"2024-01-{i % 9 + 1:02d}T10:00:00Z") for i in range(15)]
    records += [rec(artist="Other", title=f"O{i}", ts=f"2024-01-{i % 9 + 1:02d}T11:00:00Z") for i in range(5)]
    dna = music_dna(records)
    top_artist = next(f for f in dna.dimensions["loyalty"].features if f.name == "top_artist_share")
    assert top_artist.raw_value == pytest.approx(0.75)


def test_music_dna_ignores_missing_durations():
    with_durations = varied_history()
    without = [
        ListeningHistoryRecord(**{**r.model_dump(), "duration_ms": None})
        for r in with_durations
    ]
    a = music_dna(with_durations)
    b = music_dna(without)
    for name in DIMENSION_FEATURES:
        assert a.dimensions[name].score == b.dimensions[name].score


def test_as_of_excludes_later_plays_and_window_days_limits_range():
    records = daily(date(2024, 1, 1), 30, genre="Rock")
    dna = music_dna(records, as_of=date(2024, 1, 20), window_days=10)
    assert dna.as_of == date(2024, 1, 20)
    assert dna.window_days == 10
    assert dna.window_start == date(2024, 1, 11)
    assert dna.window_end == date(2024, 1, 20)
    assert dna.plays_used == 10


def test_music_dna_on_empty_input_reports_no_window():
    dna = music_dna([])
    assert dna.plays_used == 0
    assert dna.window_start is None and dna.window_end is None
    for dim in dna.dimensions.values():
        assert dim.status == STATUS_INSUFFICIENT
        assert dim.score is None


def test_invalid_window_days_is_rejected():
    with pytest.raises(ValueError):
        music_dna(varied_history(), window_days=0)


# --- Music DNA: insufficient-data guards --------------------------------------

def test_fewer_than_min_plays_makes_every_dimension_insufficient():
    records = daily(date(2024, 1, 1), metrics.MIN_PLAYS - 1, genre="Rock")
    dna = music_dna(records)
    assert dna.plays_used == metrics.MIN_PLAYS - 1
    for dim in dna.dimensions.values():
        assert dim.status == STATUS_INSUFFICIENT
        assert dim.score is None
        assert dim.formula is None
        assert dim.features == []
        assert "20" in dim.reason
        assert dim.plays_used == metrics.MIN_PLAYS - 1


def test_exactly_min_plays_is_enough():
    records = [rec(title=f"T{i}", artist=f"A{i % 4}", ts=f"2024-01-{i % 10 + 1:02d}T{i % 24:02d}:00:00Z",
                   genre="Rock") for i in range(metrics.MIN_PLAYS)]
    dna = music_dna(records)
    assert dna.dimensions["loyalty"].status == STATUS_OK


def test_short_span_makes_discovery_and_exploration_insufficient():
    records = [rec(title=f"T{i}", artist=f"A{i % 5}", ts=f"2024-01-{i % 3 + 1:02d}T{i % 24:02d}:00:00Z")
               for i in range(25)]
    dna = music_dna(records)
    assert dna.dimensions["discovery"].status == STATUS_INSUFFICIENT
    assert "7 days" in dna.dimensions["discovery"].reason
    assert dna.dimensions["exploration"].status == STATUS_INSUFFICIENT
    assert dna.dimensions["consistency"].status == STATUS_INSUFFICIENT
    assert "14 days" in dna.dimensions["consistency"].reason
    # Loyalty and diversity need no minimum span.
    assert dna.dimensions["loyalty"].status == STATUS_OK


def test_consistency_needs_two_weeks_while_discovery_needs_one():
    records = [rec(title=f"T{i}", artist=f"A{i % 6}", ts=f"2024-01-{i % 10 + 1:02d}T{i % 24:02d}:00:00Z")
               for i in range(25)]
    dna = music_dna(records)
    assert dna.dimensions["discovery"].status == STATUS_OK
    assert dna.dimensions["consistency"].status == STATUS_INSUFFICIENT


def test_single_artist_makes_diversity_insufficient():
    records = [rec(title=f"T{i}", artist="Only", ts=f"2024-01-{i % 20 + 1:02d}T10:00:00Z") for i in range(25)]
    dna = music_dna(records)
    diversity = dna.dimensions["diversity"]
    assert diversity.status == STATUS_INSUFFICIENT
    assert "2 distinct artists" in diversity.reason


def test_low_genre_coverage_excludes_genre_feature_and_rescales_weight():
    records = daily(date(2024, 1, 1), 25, genre=None)
    for i in range(5):  # 5 of 25 plays have a genre: 20% coverage
        records[i] = rec(
            title=f"T{i}", artist=f"A{i}",
            ts=records[i].timestamp.isoformat().replace("+00:00", "Z"),
            genre="Rock",
        )
    dna = music_dna(records)
    diversity = dna.dimensions["diversity"]
    assert diversity.status == STATUS_OK
    genre = next(f for f in diversity.features if f.name == "genre_entropy_normalized")
    artist = next(f for f in diversity.features if f.name == "artist_entropy_normalized")
    assert genre.available is False
    assert "coverage" in genre.unavailable_reason
    assert genre.applied_weight == 0.0
    assert artist.applied_weight == pytest.approx(1.0)
    assert diversity.score == pytest.approx(round(100 * artist.normalized_value, 1))


def test_genre_feature_included_with_sufficient_coverage():
    records = varied_history(n=120, days=60)  # 3 of every 5 plays have a genre
    dna = music_dna(records)
    diversity = dna.dimensions["diversity"]
    genre = next(f for f in diversity.features if f.name == "genre_entropy_normalized")
    assert genre.available is True
    assert genre.applied_weight == pytest.approx(0.4)


def test_genre_feature_unavailable_with_single_known_genre():
    records = varied_history(n=120, days=60)
    records = [
        ListeningHistoryRecord(**{**r.model_dump(), "genre": "Rock" if r.genre else None})
        for r in records
    ]
    dna = music_dna(records)
    genre = next(f for f in dna.dimensions["diversity"].features if f.name == "genre_entropy_normalized")
    assert genre.available is False
    assert "2 distinct known genres" in genre.unavailable_reason


def test_no_genre_data_leaves_genre_breadth_unavailable_in_exploration():
    records = daily(date(2024, 1, 1), 25, title="Song")
    records = [rec(title=f"T{i}", artist=f"A{i % 5}", ts=r.timestamp.isoformat().replace("+00:00", "Z")) for i, r in enumerate(records)]
    dna = music_dna(records)
    breadth = next(f for f in dna.dimensions["exploration"].features if f.name == "genre_breadth_normalized")
    assert breadth.available is False
    assert breadth.applied_weight == 0.0
    assert dna.dimensions["exploration"].status == STATUS_OK
