"""Ingest Spotify and Last.fm listening-history exports into canonical records.

Each file goes through four steps:

1. Parse CSV or JSON into rows. Keys are lowercased and mapped to canonical
   fields through FIELD_ALIASES. Spotify extended streaming history JSON,
   Last.fm style CSV, and the canonical sample files all load this way.
2. Normalize and validate each row. A failing row becomes a rejection with a
   reason code. Raw values never enter the audit, so the audit stays
   privacy-safe.
3. Order accepted rows by UTC timestamp.
4. Drop exact duplicates. Flag likely duplicates (same artist, track and
   platform within the duplicate window) and keep them out of `records`.

Match keys are trimmed, whitespace-collapsed and lowercased. Display values
keep their original casing.

Spotify's `ms_played` is how long a track played, not its full length. It maps
to `duration_ms` because the canonical schema has no other duration field.

Row numbers are 1-based data row numbers and exclude any CSV header.

Row rejection reasons: invalid_row, missing_required_field:<field>,
missing_source_platform, malformed_timestamp, timestamp_out_of_range,
malformed_duration, impossible_duration, schema_error:<field>.

Modification codes: naive_timestamp_assumed_utc, timestamp_converted_to_utc,
epoch_converted_to_utc, epoch_milliseconds_converted_to_utc,
zero_duration_treated_as_missing, duration_rounded_to_ms,
source_platform_defaulted.
"""

import csv
import io
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from pydantic import ValidationError

from backend.app.schemas.ingest import (
    IngestAudit,
    IngestResult,
    LikelyDuplicate,
    ModifiedRow,
    RowIssue,
)
from backend.app.schemas.listening_history import ListeningHistoryRecord

SUPPORTED_FORMATS = ("csv", "json")
DEFAULT_DUPLICATE_WINDOW_SECONDS = 30
MAX_DURATION_MS = 24 * 60 * 60 * 1000
MIN_TIMESTAMP = datetime(1990, 1, 1, tzinfo=timezone.utc)
FUTURE_TOLERANCE = timedelta(days=1)
# Numeric timestamps at or above this magnitude are epoch milliseconds.
# 1e11 seconds is in the year 5138, so no real seconds value reaches it.
EPOCH_MILLISECONDS_THRESHOLD = 100_000_000_000

FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "track_title": ("track_title", "track", "trackname", "master_metadata_track_name"),
    "artist_name": ("artist_name", "artist", "artistname", "master_metadata_album_artist_name"),
    "timestamp": ("timestamp", "ts", "endtime", "date", "uts", "played_at"),
    "duration_ms": ("duration_ms", "ms_played", "msplayed"),
    "album_or_track_id": ("album_or_track_id", "spotify_track_uri", "track_id"),
    "genre": ("genre",),
    "source_platform": ("source_platform", "platform"),
}
REQUIRED_FIELDS = ("track_title", "artist_name", "timestamp")

_NUMERIC_RE = re.compile(r"^-?\d+(\.\d+)?$")
_TEXT_TIMESTAMP_FORMATS = ("%d %b %Y, %H:%M", "%d %b %Y, %H:%M:%S", "%Y/%m/%d %H:%M:%S")

Row = Dict[str, Any]


class PreprocessingError(ValueError):
    """The whole file cannot be read. Row-level problems become rejections instead."""


class _RowError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class _Candidate:
    row: int
    record: ListeningHistoryRecord


def preprocess(
    payload: Any,
    file_format: str,
    source_platform: Optional[str] = None,
    duplicate_window_seconds: int = DEFAULT_DUPLICATE_WINDOW_SECONDS,
    now: Optional[datetime] = None,
) -> IngestResult:
    """Parse, normalize and deduplicate one export file.

    `payload` is the raw file as bytes or str. `source_platform` fills rows that
    have no platform value, such as Last.fm exports. `now` anchors the
    future-timestamp check and exists so tests can pin the clock.
    """
    fmt = file_format.strip().lower().lstrip(".")
    if fmt not in SUPPORTED_FORMATS:
        raise PreprocessingError("unsupported file format; use csv or json")
    if duplicate_window_seconds < 0:
        raise ValueError("duplicate_window_seconds must be >= 0")

    current = now if now is not None else datetime.now(timezone.utc)
    default_platform = _clean_text(source_platform)
    rows = _load_rows(_decode(payload), fmt)

    rejections: List[RowIssue] = []
    modified: List[ModifiedRow] = []
    candidates: List[_Candidate] = []
    for row_no, raw in rows:
        record, changes, reason = _normalize_row(raw, default_platform, current)
        if reason is not None:
            rejections.append(RowIssue(row=row_no, reason=reason))
            continue
        candidates.append(_Candidate(row=row_no, record=record))
        if changes:
            modified.append(ModifiedRow(row=row_no, changes=changes))

    kept, exact_dropped, likely = _deduplicate(
        candidates, timedelta(seconds=duplicate_window_seconds)
    )

    audit = IngestAudit(
        source_format=fmt,
        duplicate_window_seconds=duplicate_window_seconds,
        total_rows=len(rows),
        accepted_rows=len(kept),
        exact_duplicates_dropped=exact_dropped,
        likely_duplicates_flagged=len(likely),
        rejected_rows=len(rejections),
        modified_rows=len(modified),
        rejections=rejections,
        modified=modified,
    )
    return IngestResult(
        records=[c.record for c in kept],
        likely_duplicates=likely,
        audit=audit,
    )


def parse_timestamp(value: Any, now: datetime) -> Tuple[datetime, List[str]]:
    """Return a UTC datetime and the changes made to read it. Raises _RowError."""
    changes: List[str] = []
    if value is None or isinstance(value, bool):
        raise _RowError("malformed_timestamp")

    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, (int, float)):
        try:
            number = float(value)
        except OverflowError as exc:
            raise _RowError("timestamp_out_of_range") from exc
        parsed = _epoch_to_utc(number, changes)
    elif isinstance(value, str):
        text = value.strip()
        if _NUMERIC_RE.match(text):
            parsed = _epoch_to_utc(float(text), changes)
        else:
            parsed = _parse_text_timestamp(text)
    else:
        raise _RowError("malformed_timestamp")

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
        changes.append("naive_timestamp_assumed_utc")
    elif parsed.utcoffset() != timedelta(0):
        changes.append("timestamp_converted_to_utc")
    try:
        parsed = parsed.astimezone(timezone.utc)
    except OverflowError as exc:
        raise _RowError("timestamp_out_of_range") from exc

    if parsed < MIN_TIMESTAMP or parsed > now + FUTURE_TOLERANCE:
        raise _RowError("timestamp_out_of_range")
    return parsed, changes


def parse_duration(value: Any) -> Tuple[Optional[int], List[str]]:
    """Return milliseconds, or None when the source has no usable value. Raises _RowError.

    A zero value becomes None because zero would otherwise look like a real
    measurement.
    """
    changes: List[str] = []
    if value is None:
        return None, changes

    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None, changes
        if not _NUMERIC_RE.match(text):
            raise _RowError("malformed_duration")
        number = float(text)
    elif isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _RowError("malformed_duration")
    else:
        try:
            number = float(value)
        except OverflowError as exc:
            raise _RowError("impossible_duration") from exc

    if not math.isfinite(number):
        raise _RowError("malformed_duration")
    if number < 0 or number > MAX_DURATION_MS:
        raise _RowError("impossible_duration")

    rounded = round(number)
    if rounded == 0:
        changes.append("zero_duration_treated_as_missing")
        return None, changes
    if rounded != number:
        changes.append("duration_rounded_to_ms")
    return int(rounded), changes


def _decode(payload: Any) -> str:
    if isinstance(payload, str):
        return payload
    if isinstance(payload, (bytes, bytearray)):
        try:
            return bytes(payload).decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise PreprocessingError("file is not valid UTF-8") from exc
    raise PreprocessingError("payload must be bytes or str")


def _norm_key(key: Any) -> str:
    return str(key).strip().lower()


def _load_rows(text: str, fmt: str) -> List[Tuple[int, Optional[Row]]]:
    """Return (1-based row number, row dict or None) pairs. None marks a non-object item."""
    if fmt == "csv":
        try:
            return _load_csv_rows(text)
        except csv.Error as exc:
            raise PreprocessingError("invalid CSV") from exc

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise PreprocessingError(f"invalid JSON at line {exc.lineno}") from exc
    except (ValueError, RecursionError) as exc:
        raise PreprocessingError("invalid JSON: nesting or number too large") from exc

    if isinstance(data, dict) and isinstance(data.get("records"), list):
        items: Sequence[Any] = data["records"]
    elif isinstance(data, list):
        items = data
    else:
        raise PreprocessingError(
            "JSON must be a list of records or an object with a 'records' list"
        )
    rows: List[Tuple[int, Optional[Row]]] = []
    for row_no, item in enumerate(items, start=1):
        if isinstance(item, dict):
            rows.append((row_no, {_norm_key(k): v for k, v in item.items()}))
        else:
            rows.append((row_no, None))
    return rows


def _load_csv_rows(text: str) -> List[Tuple[int, Optional[Row]]]:
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise PreprocessingError("CSV has no header row")
    headers = {_norm_key(h) for h in reader.fieldnames if h is not None}
    missing = [
        field
        for field in REQUIRED_FIELDS
        if not any(alias in headers for alias in FIELD_ALIASES[field])
    ]
    if missing:
        raise PreprocessingError(
            "CSV is missing required column(s): " + ", ".join(missing)
        )
    return [
        (row_no, {_norm_key(k): v for k, v in raw.items() if k is not None})
        for row_no, raw in enumerate(reader, start=1)
    ]


def _pick(raw: Row, field: str) -> Any:
    """Return the first non-empty value among the aliases for `field`."""
    for alias in FIELD_ALIASES[field]:
        value = raw.get(alias)
        if isinstance(value, dict):
            # Last.fm JSON nests names as {"#text": ..., "mbid": ...}.
            value = value.get("#text") or value.get("name")
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        return value
    return None


def _clean_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    return str(value).strip() or None


def _match_key(text: Optional[str]) -> str:
    return " ".join((text or "").split()).lower()


def _normalize_row(
    raw: Optional[Row], default_platform: Optional[str], now: datetime
) -> Tuple[Optional[ListeningHistoryRecord], List[str], Optional[str]]:
    """Return (record, changes, rejection reason). Exactly one of record and reason is set."""
    if raw is None:
        return None, [], "invalid_row"

    changes: List[str] = []
    try:
        title = _clean_text(_pick(raw, "track_title"))
        if title is None:
            raise _RowError("missing_required_field:track_title")
        artist = _clean_text(_pick(raw, "artist_name"))
        if artist is None:
            raise _RowError("missing_required_field:artist_name")
        raw_timestamp = _pick(raw, "timestamp")
        if raw_timestamp is None:
            raise _RowError("missing_required_field:timestamp")
        timestamp, ts_changes = parse_timestamp(raw_timestamp, now)
        changes.extend(ts_changes)

        duration, dur_changes = parse_duration(_pick(raw, "duration_ms"))
        changes.extend(dur_changes)

        platform = _clean_text(_pick(raw, "source_platform"))
        if platform is None:
            if default_platform is None:
                raise _RowError("missing_source_platform")
            platform = default_platform
            changes.append("source_platform_defaulted")
    except _RowError as exc:
        return None, [], exc.reason

    try:
        record = ListeningHistoryRecord(
            track_title=title,
            artist_name=artist,
            timestamp=timestamp,
            duration_ms=duration,
            album_or_track_id=_clean_text(_pick(raw, "album_or_track_id")),
            genre=_clean_text(_pick(raw, "genre")),
            source_platform=platform,
        )
    except ValidationError as exc:
        field = str(exc.errors()[0]["loc"][0])
        return None, [], f"schema_error:{field}"
    return record, changes, None


def _epoch_to_utc(value: float, changes: List[str]) -> datetime:
    if not math.isfinite(value):
        raise _RowError("malformed_timestamp")
    if abs(value) >= EPOCH_MILLISECONDS_THRESHOLD:
        value /= 1000.0
        changes.append("epoch_milliseconds_converted_to_utc")
    else:
        changes.append("epoch_converted_to_utc")
    try:
        return datetime.fromtimestamp(value, tz=timezone.utc)
    except (OverflowError, OSError, ValueError) as exc:
        raise _RowError("malformed_timestamp") from exc


def _parse_text_timestamp(text: str) -> datetime:
    candidate = text
    if candidate[-1:] in ("Z", "z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        pass
    for fmt in _TEXT_TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise _RowError("malformed_timestamp")


def _deduplicate(
    candidates: List[_Candidate], window: timedelta
) -> Tuple[List[_Candidate], int, List[LikelyDuplicate]]:
    """Return (kept rows in chronological order, exact duplicates dropped, likely duplicates).

    Exact duplicates share every field after match-key normalization. Likely
    duplicates share artist, track and platform with the last kept play, and
    fall within `window` of it.
    """
    kept: List[_Candidate] = []
    seen_exact: Set[tuple] = set()
    last_kept: Dict[tuple, _Candidate] = {}
    likely: List[LikelyDuplicate] = []
    exact_dropped = 0

    for cand in sorted(candidates, key=lambda c: (c.record.timestamp, c.row)):
        rec = cand.record
        exact_key = (
            rec.timestamp,
            _match_key(rec.track_title),
            _match_key(rec.artist_name),
            rec.duration_ms,
            _match_key(rec.album_or_track_id),
            _match_key(rec.genre),
            _match_key(rec.source_platform),
        )
        if exact_key in seen_exact:
            exact_dropped += 1
            continue

        play_key = (
            _match_key(rec.artist_name),
            _match_key(rec.track_title),
            _match_key(rec.source_platform),
        )
        prior = last_kept.get(play_key)
        if prior is not None and rec.timestamp - prior.record.timestamp <= window:
            likely.append(
                LikelyDuplicate(
                    row=cand.row,
                    duplicate_of_row=prior.row,
                    seconds_apart=(rec.timestamp - prior.record.timestamp).total_seconds(),
                    record=rec,
                )
            )
            continue

        seen_exact.add(exact_key)
        last_kept[play_key] = cand
        kept.append(cand)

    return kept, exact_dropped, likely
