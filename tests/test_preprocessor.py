"""Tests for the listening-history export preprocessor."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from backend.app.services.preprocessor import (
    PreprocessingError,
    _RowError,
    parse_duration,
    parse_timestamp,
    preprocess,
)

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples"
NOW = datetime(2025, 1, 1, tzinfo=timezone.utc)


def run(payload, fmt, **kwargs):
    kwargs.setdefault("now", NOW)
    return preprocess(payload, fmt, **kwargs)


def csv_text(*lines):
    return "\n".join(lines) + "\n"


def reasons(result):
    return {(r.row, r.reason) for r in result.audit.rejections}


def changes_for(result, row):
    for item in result.audit.modified:
        if item.row == row:
            return set(item.changes)
    return set()


def audit_balances(result):
    a = result.audit
    return (
        a.accepted_rows + a.exact_duplicates_dropped + a.likely_duplicates_flagged + a.rejected_rows
        == a.total_rows
    )


# --- sample files -----------------------------------------------------------

def test_sample_csv_ingests_all_rows_cleanly():
    result = run((SAMPLES / "listening_history_sample.csv").read_bytes(), "csv")
    assert result.audit.total_rows == 10
    assert result.audit.accepted_rows == 10
    assert result.audit.rejected_rows == 0
    assert result.audit.modified_rows == 0
    assert result.records[0].track_title == "Bohemian Rhapsody"
    assert audit_balances(result)


def test_sample_json_ingests_all_rows_cleanly():
    result = run((SAMPLES / "listening_history_sample.json").read_bytes(), "json")
    assert result.audit.total_rows == 5
    assert result.audit.accepted_rows == 5
    assert audit_balances(result)


# --- source formats ---------------------------------------------------------

def test_spotify_extended_json_is_mapped():
    payload = json.dumps(
        [
            {
                "ts": "2023-06-01T10:00:00Z",
                "platform": "android",
                "ms_played": 215000,
                "master_metadata_track_name": "Song A",
                "master_metadata_album_artist_name": "Artist A",
                "spotify_track_uri": "spotify:track:abc",
            }
        ]
    )
    result = run(payload, "json")
    rec = result.records[0]
    assert rec.track_title == "Song A"
    assert rec.artist_name == "Artist A"
    assert rec.source_platform == "android"
    assert rec.duration_ms == 215000
    assert rec.album_or_track_id == "spotify:track:abc"


def test_lastfm_csv_with_epoch_and_default_platform():
    text = csv_text(
        "artist,track,uts",
        "Radiohead,Creep,1700000000",
    )
    result = run(text, "csv", source_platform="Last.fm")
    rec = result.records[0]
    assert rec.timestamp == datetime(2023, 11, 14, 22, 13, 20, tzinfo=timezone.utc)
    assert rec.source_platform == "Last.fm"
    assert changes_for(result, 1) == {"epoch_converted_to_utc", "source_platform_defaulted"}


def test_missing_platform_without_default_is_rejected():
    text = csv_text("track_title,artist_name,timestamp", "Song,Artist,2024-01-01T00:00:00Z")
    result = run(text, "csv")
    assert reasons(result) == {(1, "missing_source_platform")}


# --- timestamps -------------------------------------------------------------

def test_offset_timestamp_is_converted_to_utc():
    ts, changes = parse_timestamp("2024-01-15T16:30:00+02:00", NOW)
    assert ts == datetime(2024, 1, 15, 14, 30, tzinfo=timezone.utc)
    assert "timestamp_converted_to_utc" in changes


def test_naive_timestamp_is_assumed_utc_and_flagged():
    ts, changes = parse_timestamp("2024-01-15 14:30", NOW)
    assert ts.tzinfo is not None and ts.utcoffset().total_seconds() == 0
    assert changes == ["naive_timestamp_assumed_utc"]


def test_epoch_milliseconds_are_detected():
    ts, changes = parse_timestamp(1700000000000, NOW)
    assert ts == datetime(2023, 11, 14, 22, 13, 20, tzinfo=timezone.utc)
    assert changes == ["epoch_milliseconds_converted_to_utc"]


@pytest.mark.parametrize("bad", ["not-a-date", "2024-13-45T99:00:00Z", "nan"])
def test_malformed_timestamp_is_rejected(bad):
    text = csv_text("track_title,artist_name,timestamp,source_platform", f"Song,Artist,{bad},Spotify")
    result = run(text, "csv")
    assert reasons(result) == {(1, "malformed_timestamp")}


def test_blank_timestamp_is_reported_as_missing():
    text = csv_text("track_title,artist_name,timestamp,source_platform", "Song,Artist,  ,Spotify")
    result = run(text, "csv")
    assert reasons(result) == {(1, "missing_required_field:timestamp")}


@pytest.mark.parametrize("bad", [True, ["2024-01-01"], {"when": 1}])
def test_non_scalar_timestamp_value_is_malformed(bad):
    with pytest.raises(_RowError) as exc:
        parse_timestamp(bad, NOW)
    assert exc.value.reason == "malformed_timestamp"


def test_out_of_range_timestamp_is_rejected():
    text = csv_text(
        "track_title,artist_name,timestamp,source_platform",
        "Old,Artist,1970-01-01T00:00:00Z,Spotify",
        "Future,Artist,2099-01-01T00:00:00Z,Spotify",
    )
    result = run(text, "csv")
    assert reasons(result) == {(1, "timestamp_out_of_range"), (2, "timestamp_out_of_range")}


def test_parse_timestamp_raises_for_garbage_input():
    from backend.app.services.preprocessor import _RowError

    with pytest.raises(_RowError):
        parse_timestamp("garbage", NOW)


# --- durations --------------------------------------------------------------

def test_missing_duration_stays_none():
    text = csv_text(
        "track_title,artist_name,timestamp,duration_ms,source_platform",
        "Song,Artist,2024-01-01T00:00:00Z,,Spotify",
    )
    result = run(text, "csv")
    assert result.records[0].duration_ms is None
    assert changes_for(result, 1) == set()


def test_zero_duration_becomes_none_and_is_flagged():
    assert parse_duration(0) == (None, ["zero_duration_treated_as_missing"])
    assert parse_duration("0") == (None, ["zero_duration_treated_as_missing"])


def test_fractional_duration_is_rounded_and_flagged():
    assert parse_duration("1234.6") == (1235, ["duration_rounded_to_ms"])


@pytest.mark.parametrize("value", ["-1", -5000, "86400001"])
def test_impossible_duration_is_rejected(value):
    text = csv_text(
        "track_title,artist_name,timestamp,duration_ms,source_platform",
        f"Song,Artist,2024-01-01T00:00:00Z,{value},Spotify",
    )
    result = run(text, "csv")
    assert reasons(result) == {(1, "impossible_duration")}


def test_non_numeric_duration_is_rejected():
    text = csv_text(
        "track_title,artist_name,timestamp,duration_ms,source_platform",
        "Song,Artist,2024-01-01T00:00:00Z,three minutes,Spotify",
    )
    result = run(text, "csv")
    assert reasons(result) == {(1, "malformed_duration")}


# --- duplicates -------------------------------------------------------------

def test_exact_duplicates_are_dropped_ignoring_case_and_whitespace():
    text = csv_text(
        "track_title,artist_name,timestamp,duration_ms,source_platform",
        "Song,Artist,2024-01-01T00:00:00Z,200000,Spotify",
        "  song ,ARTIST,2024-01-01T00:00:00Z,200000,spotify",
    )
    result = run(text, "csv")
    assert len(result.records) == 1
    assert result.audit.exact_duplicates_dropped == 1
    assert result.likely_duplicates == []
    assert result.records[0].track_title == "Song"  # first display value preserved
    assert audit_balances(result)


def test_likely_duplicate_is_flagged_and_held_out():
    text = csv_text(
        "track_title,artist_name,timestamp,duration_ms,source_platform",
        "Song,Artist,2024-01-01T00:00:00Z,200000,Spotify",
        "Song,Artist,2024-01-01T00:00:10Z,,Spotify",
    )
    result = run(text, "csv")
    assert len(result.records) == 1
    assert len(result.likely_duplicates) == 1
    flagged = result.likely_duplicates[0]
    assert flagged.row == 2
    assert flagged.duplicate_of_row == 1
    assert flagged.seconds_apart == 10.0
    assert flagged.record.duration_ms is None
    assert result.audit.likely_duplicates_flagged == 1
    assert audit_balances(result)


def test_repeats_outside_window_are_both_kept():
    text = csv_text(
        "track_title,artist_name,timestamp,source_platform",
        "Song,Artist,2024-01-01T00:00:00Z,Spotify",
        "Song,Artist,2024-01-01T00:05:00Z,Spotify",
    )
    result = run(text, "csv")
    assert len(result.records) == 2
    assert result.likely_duplicates == []


def test_likely_duplicate_window_is_configurable():
    text = csv_text(
        "track_title,artist_name,timestamp,source_platform",
        "Song,Artist,2024-01-01T00:00:00Z,Spotify",
        "Song,Artist,2024-01-01T00:00:10Z,Spotify",
    )
    result = run(text, "csv", duplicate_window_seconds=5)
    assert len(result.records) == 2
    assert result.likely_duplicates == []


def test_different_platforms_are_not_likely_duplicates():
    text = csv_text(
        "track_title,artist_name,timestamp,source_platform",
        "Song,Artist,2024-01-01T00:00:00Z,Spotify",
        "Song,Artist,2024-01-01T00:00:05Z,Apple Music",
    )
    result = run(text, "csv")
    assert len(result.records) == 2


# --- ordering, rejections, privacy ------------------------------------------

def test_records_are_sorted_chronologically():
    text = csv_text(
        "track_title,artist_name,timestamp,source_platform",
        "B,Artist,2024-03-01T00:00:00Z,Spotify",
        "A,Artist,2024-01-01T00:00:00Z,Spotify",
    )
    result = run(text, "csv")
    assert [r.track_title for r in result.records] == ["A", "B"]


def test_rejection_audit_does_not_contain_raw_values():
    text = csv_text(
        "track_title,artist_name,timestamp,source_platform",
        "Secret Track Name,Secret Artist,not-a-date,Spotify",
    )
    result = run(text, "csv")
    assert reasons(result) == {(1, "malformed_timestamp")}
    dumped = result.audit.model_dump_json()
    assert "Secret Track Name" not in dumped
    assert "Secret Artist" not in dumped


def test_json_non_object_item_is_rejected_as_invalid_row():
    payload = json.dumps([42, {"track_title": "Song", "artist_name": "Artist", "timestamp": "2024-01-01T00:00:00Z", "source_platform": "Spotify"}])
    result = run(payload, "json")
    assert reasons(result) == {(1, "invalid_row")}
    assert len(result.records) == 1


def test_missing_required_title_is_rejected():
    text = csv_text(
        "track_title,artist_name,timestamp,source_platform",
        " ,Artist,2024-01-01T00:00:00Z,Spotify",
    )
    result = run(text, "csv")
    assert reasons(result) == {(1, "missing_required_field:track_title")}


def test_header_only_csv_yields_no_records():
    result = run("track_title,artist_name,timestamp,source_platform\n", "csv")
    assert result.audit.total_rows == 0
    assert result.records == []


# --- file-level errors ------------------------------------------------------

def test_csv_missing_required_column_raises():
    with pytest.raises(PreprocessingError, match="timestamp"):
        run("track_title,artist_name\nSong,Artist\n", "csv")


def test_invalid_json_raises():
    with pytest.raises(PreprocessingError, match="invalid JSON"):
        run("[{", "json")


def test_json_without_record_list_raises():
    with pytest.raises(PreprocessingError):
        run('{"items": []}', "json")


def test_invalid_utf8_raises():
    with pytest.raises(PreprocessingError, match="UTF-8"):
        run(b"\xff\xfe\x00bad", "csv")


def test_unsupported_format_raises():
    with pytest.raises(PreprocessingError):
        run("x", "xml")


def test_utf8_bom_is_accepted():
    payload = "\ufefftrack_title,artist_name,timestamp,source_platform\nSong,Artist,2024-01-01T00:00:00Z,Spotify\n".encode("utf-8")
    result = run(payload, "csv")
    assert result.records[0].track_title == "Song"
