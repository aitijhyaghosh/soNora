"""Deterministic recommendations derived from an existing analysis."""
import json
from pathlib import Path
from typing import Dict, List, Optional, Sequence
from backend.app.schemas.analysis import AnalysisSummary
from backend.app.schemas.listening_history import ListeningHistoryRecord
from backend.app.schemas.recommendations import Recommendation, RecommendationsResponse

_CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "trend_genres.json"


def _key(value: Optional[str]) -> str:
    return " ".join((value or "").split()).lower()


def _catalog() -> list[dict]:
    with _CATALOG_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def build_recommendations(summary: AnalysisSummary, records: Sequence[ListeningHistoryRecord]) -> RecommendationsResponse:
    """Build the same ordered payload every time for the same stored analysis."""
    stats = summary.listening_stats
    dna = summary.music_dna
    history: List[Recommendation] = []
    if stats.top_artists:
        artist = stats.top_artists[0]
        share = artist.plays / max(stats.total_plays, 1)
        history.append(Recommendation(
            id="top-artist", kind="history_analytics", title=f"Stay with {artist.artist_name}",
            reason=f"{artist.artist_name} leads your history with {artist.plays} plays ({share:.0%}). Try a deeper cut or a live version.",
            novelty_label="familiar favorite", evidence=[f"Top artist: {artist.plays} plays", f"{share:.0%} of all plays"],
        ))
    if stats.top_tracks:
        track = stats.top_tracks[0]
        history.append(Recommendation(
            id="top-track", kind="history_analytics", title=f"Build around {track.track_title}",
            reason=f"You return to {track.track_title} by {track.artist_name}. Explore adjacent releases from the same era or collaborators.",
            novelty_label="familiar favorite", evidence=[f"Top track: {track.plays} plays", f"Artist: {track.artist_name}"],
        ))
    if stats.plays_by_hour:
        peak_hour, peak_plays = max(stats.plays_by_hour.items(), key=lambda item: (-item[1], int(item[0])))
        history.append(Recommendation(
            id="peak-hour", kind="history_analytics", title=f"Make {int(peak_hour):02d}:00 UTC a listening window",
            reason=f"Your listening peaks around {int(peak_hour):02d}:00 UTC. Save a discovery playlist for that window.",
            novelty_label="routine-based", evidence=[f"Peak hour: {int(peak_hour):02d}:00 UTC", f"{peak_plays} plays in that hour"],
        ))
    if stats.longest_streak and stats.longest_streak.length:
        streak = stats.longest_streak
        history.append(Recommendation(
            id="streak", kind="history_analytics", title=f"Extend your {streak.length}-day streak",
            reason=f"Your longest active run was {streak.length} days. A short, intentional listening session can keep the habit going.",
            novelty_label="habit-building", evidence=[f"Longest streak: {streak.length} days"],
        ))
    scored = [(d.score or 0, name, d) for name, d in dna.dimensions.items() if d.status == "ok" and d.score is not None]
    if scored:
        score, name, dimension = max(scored, key=lambda item: (-item[0], item[1]))
        label = name.replace("_", " ").title()
        history.append(Recommendation(
            id=f"dna-{name}", kind="history_analytics", title=f"Use your {label.lower()} strength",
            reason=f"Your {label} score is {score:.1f}/100. Choose a session that emphasizes this pattern, then compare how it feels.",
            novelty_label="analysis-led", evidence=[f"{label}: {score:.1f}/100", dimension.reason or "Dimension has enough data"],
        ))
    if not history:
        history.append(Recommendation(
            id="history-insufficient", kind="history_analytics", title="Keep listening to unlock a personal pattern",
            reason="There is not enough history for a grounded analytics suggestion yet.",
            novelty_label="needs more data", evidence=[f"{stats.total_plays} plays available"],
        ))

    known = {_key(record.genre) for record in records if _key(record.genre)}
    counts: Dict[str, int] = {}
    for record in records:
        genre = _key(record.genre)
        if genre:
            counts[genre] = counts.get(genre, 0) + 1
    metadata_sparse = not known or summary.diversity_report.known_genre_plays < max(3, summary.plays_used // 5)
    candidates = []
    for index, item in enumerate(_catalog()):
        genre_key = _key(item["genre"])
        if genre_key in known and counts.get(genre_key, 0) > 2:
            continue
        bridge = sum(1 for related in item.get("related_to", []) if _key(related) in known)
        # Prefer a connected genre, then a genre absent from history, then catalog order.
        candidates.append((-
            bridge, 0 if genre_key not in known else 1, index, item, counts.get(genre_key, 0)))
    candidates.sort(key=lambda value: value[:3])
    trends: List[Recommendation] = []
    for _, _, _, item, observed in candidates[:5]:
        genre = item["genre"]
        if metadata_sparse:
            label = "exploratory: genre metadata is sparse"
            reason = f"Try {genre} as a clean experiment. Your file has limited genre metadata, so this pick is based on the curated trend catalog rather than a strong history bridge."
        elif observed:
            label = "novel variation: lightly heard"
            reason = f"You have only {observed} recorded {genre} play{'s' if observed != 1 else ''}. {item['description']}"
        else:
            label = "novel: absent from history"
            reason = f"{genre} is absent from your recorded genres. {item['description']}"
        related = ", ".join(item.get("related_to", []))
        bridge = f"Related to your genres: {related}." if related else "No direct genre bridge was available."
        trends.append(Recommendation(
            id=f"trend-{genre_key.replace(' ', '-')}", kind="new_genre_trend", title=genre,
            reason=f"{reason} {bridge}", novelty_label=label,
            evidence=[f"Known genre plays: {summary.diversity_report.known_genre_plays}", f"Diversity score: {dna.dimensions['diversity'].score if dna.dimensions['diversity'].status == 'ok' else 'insufficient data'}"], genre=genre,
        ))
    return RecommendationsResponse(analysis_id=summary.id, history_analytics=history, new_genre_trends=trends)
