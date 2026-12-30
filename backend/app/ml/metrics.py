"""Listening statistics, diversity entropy and Music DNA scores.

All functions are pure. They take canonical ListeningHistoryRecord objects and
return dataclasses. Conventions shared across the module:

- Timestamps are read as UTC. A naive timestamp is treated as UTC.
- Track identity is (artist, title) after trimming, collapsing internal
  whitespace and lowercasing. Display names come from the earliest play.
- A None duration is excluded from duration sums and averages. It is never
  counted as 0. A stored 0 is a real value and is kept as-is.
- A None or blank genre is unknown. It is never given a label and is left out
  of genre entropy. The counts are reported in DiversityReport.
- Entropy is in nats (natural log). For K observed categories, H lies in
  [0, ln K]. Normalized entropy H / ln K lies in [0, 1] and is None when K < 2.
- Each Music DNA dimension is a weighted sum of features. Every feature is
  normalized to [0, 1], so the score runs from 0 to 100. Base weights sum to 1
  per dimension. When a feature is unavailable (for example, genre coverage is
  too low), the remaining weights are rescaled to sum to 1, and the breakdown
  records the exclusion.
"""

import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Tuple

from backend.app.schemas.listening_history import ListeningHistoryRecord

WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# Insufficient-data thresholds.
MIN_PLAYS = 20
MIN_SPAN_DAYS = 7              # Discovery and Exploration
MIN_SPAN_DAYS_CONSISTENCY = 14
MIN_DISTINCT_ARTISTS = 2       # Diversity
GENRE_MIN_COVERAGE = 0.5       # share of plays with a known genre

# Normalization caps for count-based features.
ARTIST_RATE_CAP_PER_WEEK = 10.0
GENRE_BREADTH_CAP = 10
TOP_TRACK_COUNT = 5

STATUS_OK = "ok"
STATUS_INSUFFICIENT = "insufficient_data"

# dimension -> ordered (feature name, base weight, description). Weights sum to 1.
DIMENSION_FEATURES: Dict[str, Tuple[Tuple[str, float, str], ...]] = {
    "discovery": (
        ("track_novelty", 0.6, "distinct tracks / plays"),
        ("late_artist_share", 0.4,
         "artists first heard after the window midpoint / distinct artists"),
    ),
    "loyalty": (
        ("top_artist_share", 0.5, "plays of the most-played artist / plays"),
        ("top5_track_share", 0.5,
         f"plays of the top {TOP_TRACK_COUNT} tracks / plays"),
    ),
    "diversity": (
        ("artist_entropy_normalized", 0.6, "H(artist plays) / ln(distinct artists)"),
        ("genre_entropy_normalized", 0.4,
         "H(known genres) / ln(distinct known genres); needs genre coverage >= 50%"),
    ),
    "consistency": (
        ("active_day_ratio", 0.5, "days with a play / days in the window"),
        ("hour_concentration", 0.25, "1 - H(UTC hour counts) / ln 24"),
        ("weekday_concentration", 0.25, "1 - H(weekday counts) / ln 7"),
    ),
    "exploration": (
        ("artist_rate_normalized", 0.5,
         f"min(distinct artists per week / {ARTIST_RATE_CAP_PER_WEEK:g}, 1)"),
        ("genre_breadth_normalized", 0.5,
         f"min(distinct known genres / {GENRE_BREADTH_CAP}, 1); needs genre coverage >= 50%"),
    ),
}


# --- entropy -----------------------------------------------------------------

def shannon_entropy(counts: Iterable[int]) -> float:
    """Return H = -sum(p_i * ln p_i) in nats. Returns 0.0 when there are no counts."""
    values = list(counts)
    if any(c < 0 for c in values):
        raise ValueError("counts must be non-negative")
    positive = [c for c in values if c > 0]
    total = sum(positive)
    if total == 0:
        return 0.0
    h = -sum((c / total) * math.log(c / total) for c in positive)
    return max(0.0, h)


def normalized_entropy(counts: Iterable[int], support: Optional[int] = None) -> Optional[float]:
    """Return H / ln(K), clamped to [0, 1].

    K is `support` when given, which suits fixed bins such as 24 hours or 7
    weekdays. Otherwise K is the number of non-zero categories, and the result
    is None when K < 2 because the ratio is undefined.
    """
    values = list(counts)
    if support is None:
        k = sum(1 for c in values if c > 0)
        if k < 2:
            return None
    else:
        if support < 2:
            raise ValueError("support must be at least 2")
        k = support
    return min(1.0, shannon_entropy(values) / math.log(k))


# --- shared helpers -----------------------------------------------------------

def _utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def _as_date(value: date) -> date:
    if isinstance(value, datetime):
        return _utc(value).date()
    return value


def _match_key(text: str) -> str:
    return " ".join(text.split()).lower()


def _genre_key(genre: Optional[str]) -> Optional[str]:
    if genre is None:
        return None
    return _match_key(genre) or None


def _sorted_utc(records: Iterable[ListeningHistoryRecord]) -> List[Tuple[datetime, ListeningHistoryRecord]]:
    pairs = [(_utc(r.timestamp), r) for r in records]
    pairs.sort(key=lambda pair: pair[0])
    return pairs


# --- streaks ------------------------------------------------------------------

@dataclass(frozen=True)
class Streak:
    """A run of consecutive UTC days with at least one play. `length` is in days."""

    length: int
    start: Optional[date]
    end: Optional[date]


def compute_streaks(
    play_dates: Iterable[date], as_of: Optional[date] = None
) -> Tuple[Optional[Streak], Streak]:
    """Return (longest streak, current streak).

    Several plays on one day count as one active day. The current streak is the
    run of active days that ends on `as_of`. It is 0 when `as_of` has no play.
    `as_of` defaults to the latest play date. When two runs tie for longest, the
    earlier run is returned.
    """
    days = sorted(set(play_dates))
    if not days:
        return None, Streak(length=0, start=None, end=None)

    runs: List[Tuple[date, date]] = []
    run_start = prev = days[0]
    for day in days[1:]:
        if (day - prev).days != 1:
            runs.append((run_start, prev))
            run_start = day
        prev = day
    runs.append((run_start, prev))

    best_start, best_end = max(runs, key=lambda run: (run[1] - run[0]).days)
    longest = Streak(length=(best_end - best_start).days + 1, start=best_start, end=best_end)

    day_set = set(days)
    ref = as_of if as_of is not None else days[-1]
    current = Streak(length=0, start=None, end=None)
    if ref in day_set:
        start = ref
        while start - timedelta(days=1) in day_set:
            start -= timedelta(days=1)
        current = Streak(length=(ref - start).days + 1, start=start, end=ref)
    return longest, current


# --- listening statistics -----------------------------------------------------

@dataclass(frozen=True)
class RankedArtist:
    artist_name: str
    plays: int


@dataclass(frozen=True)
class RankedTrack:
    artist_name: str
    track_title: str
    plays: int


@dataclass
class ListeningStats:
    total_plays: int
    unique_tracks: int
    unique_artists: int
    first_play: Optional[datetime]
    last_play: Optional[datetime]
    total_listening_ms: int
    plays_with_duration: int
    plays_missing_duration: int
    average_duration_ms: Optional[float]
    longest_streak: Optional[Streak]
    current_streak: Streak
    plays_by_hour: Dict[int, int]
    plays_by_weekday: Dict[str, int]
    plays_by_month: Dict[str, int]
    top_artists: List[RankedArtist]
    top_tracks: List[RankedTrack]


def listening_stats(
    records: Iterable[ListeningHistoryRecord],
    as_of: Optional[date] = None,
    top_n: int = 10,
) -> ListeningStats:
    """Summarize plays. `as_of` sets the reference day for the current streak."""
    if top_n < 0:
        raise ValueError("top_n must be >= 0")
    plays = _sorted_utc(records)

    artist_counts: Counter = Counter()
    artist_names: Dict[str, str] = {}
    track_counts: Counter = Counter()
    track_names: Dict[Tuple[str, str], Tuple[str, str]] = {}
    hour_counts = {h: 0 for h in range(24)}
    weekday_counts = {name: 0 for name in WEEKDAY_NAMES}
    month_counts: Counter = Counter()
    known_durations: List[int] = []

    for ts, rec in plays:
        ak = _match_key(rec.artist_name)
        tk = (ak, _match_key(rec.track_title))
        artist_counts[ak] += 1
        artist_names.setdefault(ak, rec.artist_name)
        track_counts[tk] += 1
        track_names.setdefault(tk, (rec.artist_name, rec.track_title))
        hour_counts[ts.hour] += 1
        weekday_counts[WEEKDAY_NAMES[ts.weekday()]] += 1
        month_counts[f"{ts.year:04d}-{ts.month:02d}"] += 1
        if rec.duration_ms is not None:
            known_durations.append(rec.duration_ms)

    total_ms = sum(known_durations)
    average_ms = total_ms / len(known_durations) if known_durations else None

    longest, current = compute_streaks((ts.date() for ts, _ in plays), as_of=_as_date(as_of) if as_of else None)

    top_artist_items = sorted(artist_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:top_n]
    top_track_items = sorted(track_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:top_n]

    return ListeningStats(
        total_plays=len(plays),
        unique_tracks=len(track_counts),
        unique_artists=len(artist_counts),
        first_play=plays[0][0] if plays else None,
        last_play=plays[-1][0] if plays else None,
        total_listening_ms=total_ms,
        plays_with_duration=len(known_durations),
        plays_missing_duration=len(plays) - len(known_durations),
        average_duration_ms=average_ms,
        longest_streak=longest,
        current_streak=current,
        plays_by_hour=hour_counts,
        plays_by_weekday=weekday_counts,
        plays_by_month=dict(sorted(month_counts.items())),
        top_artists=[RankedArtist(artist_names[k], n) for k, n in top_artist_items],
        top_tracks=[
            RankedTrack(track_names[k][0], track_names[k][1], n) for k, n in top_track_items
        ],
    )


# --- diversity ----------------------------------------------------------------

@dataclass(frozen=True)
class EntropyResult:
    plays: int                    # plays in the distribution
    distinct: int                 # categories with at least one play
    entropy: float                # H in nats
    normalized: Optional[float]   # H / ln(distinct) in [0, 1]; None when distinct < 2


@dataclass(frozen=True)
class DiversityReport:
    artists: EntropyResult
    genres: EntropyResult         # computed over plays with a known genre only
    known_genre_plays: int
    unknown_genre_plays: int
    unknown_genre_share: Optional[float]   # None when there are no plays


def _entropy_result(counts: Counter) -> EntropyResult:
    values = list(counts.values())
    return EntropyResult(
        plays=sum(values),
        distinct=sum(1 for v in values if v > 0),
        entropy=shannon_entropy(values),
        normalized=normalized_entropy(values),
    )


def diversity_report(records: Iterable[ListeningHistoryRecord]) -> DiversityReport:
    """Entropy of plays across artists and genres.

    Plays with no genre are counted as unknown. They are not given a label and
    do not enter the genre distribution.
    """
    rows = list(records)
    artist_counts: Counter = Counter(_match_key(r.artist_name) for r in rows)
    genre_counts: Counter = Counter()
    unknown = 0
    for rec in rows:
        gk = _genre_key(rec.genre)
        if gk is None:
            unknown += 1
        else:
            genre_counts[gk] += 1
    total = len(rows)
    return DiversityReport(
        artists=_entropy_result(artist_counts),
        genres=_entropy_result(genre_counts),
        known_genre_plays=total - unknown,
        unknown_genre_plays=unknown,
        unknown_genre_share=(unknown / total) if total else None,
    )


# --- Music DNA ----------------------------------------------------------------

@dataclass
class FeatureBreakdown:
    name: str
    description: str
    raw_value: Optional[float]
    normalized_value: Optional[float]     # in [0, 1]
    base_weight: float
    applied_weight: float                 # 0.0 when unavailable; rescaled otherwise
    contribution: float                   # applied_weight * normalized_value * 100
    available: bool
    unavailable_reason: Optional[str] = None


@dataclass
class DimensionScore:
    name: str
    status: str                           # "ok" or "insufficient_data"
    score: Optional[float]                # 0-100, rounded to 1 decimal; None when insufficient
    formula: Optional[str]
    features: List[FeatureBreakdown] = field(default_factory=list)
    window_start: Optional[date] = None
    window_end: Optional[date] = None
    plays_used: int = 0
    reason: Optional[str] = None


@dataclass
class MusicDNA:
    as_of: Optional[date]
    window_days: Optional[int]
    window_start: Optional[date]
    window_end: Optional[date]
    plays_used: int
    dimensions: Dict[str, DimensionScore]


@dataclass
class _Window:
    plays: List[Tuple[datetime, ListeningHistoryRecord]]
    first_date: date
    last_date: date
    span_days: int
    active_days: int
    artist_counts: Counter
    track_counts: Counter
    artist_first_offset: Dict[str, int]
    hour_counts: List[int]
    weekday_counts: List[int]
    known_genre_counts: Counter


_Value = Tuple[Optional[float], Optional[float], Optional[str]]  # raw, normalized, unavailable reason


def _build_window(plays: List[Tuple[datetime, ListeningHistoryRecord]]) -> _Window:
    dates = [ts.date() for ts, _ in plays]
    first, last = dates[0], dates[-1]
    artist_counts: Counter = Counter()
    track_counts: Counter = Counter()
    artist_first_offset: Dict[str, int] = {}
    hour_counts = [0] * 24
    weekday_counts = [0] * 7
    known_genre_counts: Counter = Counter()

    for ts, rec in plays:
        ak = _match_key(rec.artist_name)
        artist_counts[ak] += 1
        track_counts[(ak, _match_key(rec.track_title))] += 1
        artist_first_offset.setdefault(ak, (ts.date() - first).days)
        hour_counts[ts.hour] += 1
        weekday_counts[ts.weekday()] += 1
        gk = _genre_key(rec.genre)
        if gk is not None:
            known_genre_counts[gk] += 1

    return _Window(
        plays=plays,
        first_date=first,
        last_date=last,
        span_days=(last - first).days + 1,
        active_days=len(set(dates)),
        artist_counts=artist_counts,
        track_counts=track_counts,
        artist_first_offset=artist_first_offset,
        hour_counts=hour_counts,
        weekday_counts=weekday_counts,
        known_genre_counts=known_genre_counts,
    )


def _genre_coverage_reason(known: int, total: int) -> Optional[str]:
    coverage = known / total
    if coverage < GENRE_MIN_COVERAGE:
        return (
            f"genre coverage {coverage:.0%} is below the "
            f"{GENRE_MIN_COVERAGE:.0%} minimum"
        )
    return None


def _feature_values(dim: str, w: _Window) -> Dict[str, _Value]:
    n = len(w.plays)

    if dim == "discovery":
        midpoint = (w.span_days - 1) / 2
        late = sum(1 for offset in w.artist_first_offset.values() if offset > midpoint)
        novelty = len(w.track_counts) / n
        late_share = late / len(w.artist_first_offset)
        return {
            "track_novelty": (novelty, novelty, None),
            "late_artist_share": (late_share, late_share, None),
        }

    if dim == "loyalty":
        top_artist = max(w.artist_counts.values()) / n
        top_tracks = sum(c for _, c in sorted(w.track_counts.items(), key=lambda kv: -kv[1])[:TOP_TRACK_COUNT]) / n
        return {
            "top_artist_share": (top_artist, top_artist, None),
            "top5_track_share": (top_tracks, top_tracks, None),
        }

    if dim == "diversity":
        artist_h = shannon_entropy(w.artist_counts.values())
        artist_norm = normalized_entropy(w.artist_counts.values())
        if artist_norm is None:
            artist_value: _Value = (artist_h, None, f"needs at least {MIN_DISTINCT_ARTISTS} distinct artists")
        else:
            artist_value = (artist_h, artist_norm, None)

        known = sum(w.known_genre_counts.values())
        reason = _genre_coverage_reason(known, n)
        if reason is None and normalized_entropy(w.known_genre_counts.values()) is None:
            reason = "needs at least 2 distinct known genres"
        if reason is None:
            genre_value: _Value = (
                shannon_entropy(w.known_genre_counts.values()),
                normalized_entropy(w.known_genre_counts.values()),
                None,
            )
        else:
            genre_value = (None, None, reason)
        return {
            "artist_entropy_normalized": artist_value,
            "genre_entropy_normalized": genre_value,
        }

    if dim == "consistency":
        active_ratio = w.active_days / w.span_days
        hour_concentration = 1.0 - normalized_entropy(w.hour_counts, support=24)
        weekday_concentration = 1.0 - normalized_entropy(w.weekday_counts, support=7)
        return {
            "active_day_ratio": (active_ratio, active_ratio, None),
            "hour_concentration": (
                shannon_entropy(w.hour_counts), hour_concentration, None
            ),
            "weekday_concentration": (
                shannon_entropy(w.weekday_counts), weekday_concentration, None
            ),
        }

    if dim == "exploration":
        rate = len(w.artist_counts) / (w.span_days / 7)
        rate_norm = min(rate / ARTIST_RATE_CAP_PER_WEEK, 1.0)
        known_distinct = len(w.known_genre_counts)
        reason = _genre_coverage_reason(sum(w.known_genre_counts.values()), n)
        if reason is None and known_distinct == 0:
            reason = "no known genres in the window"
        if reason is None:
            breadth_norm = min(known_distinct / GENRE_BREADTH_CAP, 1.0)
            genre_value = (float(known_distinct), breadth_norm, None)
        else:
            genre_value = (None, None, reason)
        return {
            "artist_rate_normalized": (rate, rate_norm, None),
            "genre_breadth_normalized": genre_value,
        }

    raise ValueError(f"unknown dimension: {dim}")


def _gate(dim: str, w: Optional[_Window], plays_in_window: int) -> Optional[str]:
    if plays_in_window < MIN_PLAYS:
        return f"needs at least {MIN_PLAYS} plays in the window; has {plays_in_window}"
    if w is None:
        return "no plays in the window"
    if dim == "consistency":
        min_span = MIN_SPAN_DAYS_CONSISTENCY
    elif dim in ("discovery", "exploration"):
        min_span = MIN_SPAN_DAYS
    else:
        min_span = 1
    if w.span_days < min_span:
        return f"needs at least {min_span} days of history; window spans {w.span_days}"
    return None


def _insufficient(dim: str, reason: str, w: Optional[_Window]) -> DimensionScore:
    return DimensionScore(
        name=dim,
        status=STATUS_INSUFFICIENT,
        score=None,
        formula=None,
        window_start=w.first_date if w else None,
        window_end=w.last_date if w else None,
        plays_used=len(w.plays) if w else 0,
        reason=reason,
    )


def _score_dimension(dim: str, w: _Window) -> DimensionScore:
    reason = _gate(dim, w, len(w.plays))
    values: Dict[str, _Value] = {}
    if reason is None:
        values = _feature_values(dim, w)
        if dim == "diversity" and values["artist_entropy_normalized"][1] is None:
            reason = values["artist_entropy_normalized"][2]
    if reason is not None:
        return _insufficient(dim, reason, w)

    base = DIMENSION_FEATURES[dim]
    available_weight = sum(bw for name, bw, _ in base if values[name][1] is not None)

    features: List[FeatureBreakdown] = []
    for name, base_weight, description in base:
        raw, norm, unavailable = values[name]
        if norm is None:
            features.append(FeatureBreakdown(
                name=name, description=description, raw_value=raw, normalized_value=None,
                base_weight=base_weight, applied_weight=0.0, contribution=0.0,
                available=False, unavailable_reason=unavailable,
            ))
            continue
        applied = base_weight / available_weight
        features.append(FeatureBreakdown(
            name=name, description=description, raw_value=raw, normalized_value=norm,
            base_weight=base_weight, applied_weight=applied,
            contribution=applied * norm * 100.0, available=True,
        ))

    score = round(sum(f.contribution for f in features), 1)
    terms = " + ".join(
        f"{f.applied_weight:.3f} x {f.name}" for f in features if f.available
    )
    return DimensionScore(
        name=dim,
        status=STATUS_OK,
        score=score,
        formula=f"score = 100 x ({terms})",
        features=features,
        window_start=w.first_date,
        window_end=w.last_date,
        plays_used=len(w.plays),
    )


def music_dna(
    records: Iterable[ListeningHistoryRecord],
    as_of: Optional[date] = None,
    window_days: Optional[int] = None,
) -> MusicDNA:
    """Score the five Music DNA dimensions from 0 to 100.

    The window ends on `as_of` (default: the latest play date) and spans
    `window_days` days (default: all plays up to `as_of`). Plays after `as_of`
    are ignored. Each dimension reports its own status. A dimension that misses
    a minimum threshold returns score None and status "insufficient_data".
    """
    if window_days is not None and window_days < 1:
        raise ValueError("window_days must be >= 1")

    plays = _sorted_utc(records)
    ref: Optional[date] = None
    selected: List[Tuple[datetime, ListeningHistoryRecord]] = []
    if plays:
        ref = _as_date(as_of) if as_of is not None else plays[-1][0].date()
        selected = [p for p in plays if p[0].date() <= ref]
        if window_days is not None:
            start = ref - timedelta(days=window_days - 1)
            selected = [p for p in selected if p[0].date() >= start]

    if selected:
        window = _build_window(selected)
        dimensions = {dim: _score_dimension(dim, window) for dim in DIMENSION_FEATURES}
        window_start, window_end = window.first_date, window.last_date
    else:
        window = None
        dimensions = {
            dim: _insufficient(dim, f"needs at least {MIN_PLAYS} plays in the window; has 0", None)
            for dim in DIMENSION_FEATURES
        }
        window_start = window_end = None

    return MusicDNA(
        as_of=ref,
        window_days=window_days,
        window_start=window_start,
        window_end=window_end,
        plays_used=len(selected),
        dimensions=dimensions,
    )


__all__ = [
    "DIMENSION_FEATURES",
    "DimensionScore",
    "DiversityReport",
    "EntropyResult",
    "FeatureBreakdown",
    "ListeningStats",
    "MIN_PLAYS",
    "MusicDNA",
    "RankedArtist",
    "RankedTrack",
    "STATUS_INSUFFICIENT",
    "STATUS_OK",
    "Streak",
    "compute_streaks",
    "diversity_report",
    "listening_stats",
    "music_dna",
    "normalized_entropy",
    "shannon_entropy",
]
