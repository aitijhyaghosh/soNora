"""Validation tests for the ListeningHistoryRecord schema."""

from datetime import datetime

import pytest
from pydantic import ValidationError

from backend.app.schemas import ListeningHistoryBatch, ListeningHistoryRecord


def valid_payload(**overrides):
    payload = {
        "track_title": "Bohemian Rhapsody",
        "artist_name": "Queen",
        "timestamp": "2024-01-15T14:30:00Z",
        "duration_ms": 354000,
        "album_or_track_id": "track_12345",
        "genre": "Rock",
        "source_platform": "Spotify",
    }
    payload.update(overrides)
    return payload


def test_valid_full_payload_parses():
    record = ListeningHistoryRecord(**valid_payload())
    assert record.track_title == "Bohemian Rhapsody"
    assert record.artist_name == "Queen"
    assert record.timestamp.replace(tzinfo=None) == datetime(2024, 1, 15, 14, 30, 0)
    assert record.duration_ms == 354000
    assert record.album_or_track_id == "track_12345"
    assert record.genre == "Rock"
    assert record.source_platform == "Spotify"


def test_optional_fields_default_to_none():
    payload = valid_payload()
    for key in ("duration_ms", "album_or_track_id", "genre"):
        del payload[key]
    record = ListeningHistoryRecord(**payload)
    assert record.duration_ms is None
    assert record.album_or_track_id is None
    assert record.genre is None


def test_strings_are_stripped():
    record = ListeningHistoryRecord(
        **valid_payload(track_title="  Hey Jude  ", artist_name=" The Beatles ")
    )
    assert record.track_title == "Hey Jude"
    assert record.artist_name == "The Beatles"


@pytest.mark.parametrize("missing", ["track_title", "artist_name", "timestamp", "source_platform"])
def test_missing_required_field_is_rejected(missing):
    payload = valid_payload()
    del payload[missing]
    with pytest.raises(ValidationError):
        ListeningHistoryRecord(**payload)


@pytest.mark.parametrize("field", ["track_title", "artist_name", "source_platform"])
@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_required_string_is_rejected(field, blank):
    with pytest.raises(ValidationError):
        ListeningHistoryRecord(**valid_payload(**{field: blank}))


def test_negative_duration_is_rejected():
    with pytest.raises(ValidationError):
        ListeningHistoryRecord(**valid_payload(duration_ms=-1))


def test_non_numeric_duration_is_rejected():
    with pytest.raises(ValidationError):
        ListeningHistoryRecord(**valid_payload(duration_ms="long"))


def test_invalid_timestamp_is_rejected():
    with pytest.raises(ValidationError):
        ListeningHistoryRecord(**valid_payload(timestamp="not-a-date"))


def test_batch_holds_multiple_records():
    batch = ListeningHistoryBatch(
        records=[
            ListeningHistoryRecord(**valid_payload()),
            ListeningHistoryRecord(**valid_payload(track_title="Hey Jude", artist_name="The Beatles")),
        ]
    )
    assert [r.track_title for r in batch.records] == ["Bohemian Rhapsody", "Hey Jude"]
