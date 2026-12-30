"""Integration tests: import, persistence, retrieval, comparison and export."""

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.ml import MIN_PLAYS

ROOT = Path(__file__).resolve().parents[1]
BASE = "/api/v1/analyses"
DIMENSIONS = {"discovery", "loyalty", "diversity", "consistency", "exploration"}
START = datetime(2024, 1, 1, 8, tzinfo=timezone.utc)


@pytest.fixture
def database_url(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'integration.db'}"
    monkeypatch.setenv("SONORA_DATABASE_URL", url)
    return url


@pytest.fixture
def client(database_url):
    with TestClient(app) as test_client:
        yield test_client


def history(plays=40, artists=("Alpha", "Beta", "Gamma"), genres=("Rock", "Pop"), prefix="Track"):
    """One play per day, cycling through artists, genres and twelve titles."""
    return [
        {
            "track_title": f"{prefix} {i % 12}",
            "artist_name": artists[i % len(artists)],
            "timestamp": (START + timedelta(days=i, hours=i % 5)).isoformat(),
            "duration_ms": 180_000 + i,
            "genre": genres[i % len(genres)] if genres else None,
            "source_platform": "Spotify",
        }
        for i in range(plays)
    ]


def import_records(client, records, **extra):
    response = client.post(
        f"{BASE}/import",
        json={"file_content": json.dumps(records), "file_format": "json", **extra},
    )
    assert response.status_code == 201, response.text
    return response.json()["analysis"]


def compare(client, left, right):
    response = client.post(
        f"{BASE}/compare",
        json={"left_analysis_id": left["id"], "right_analysis_id": right["id"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def export(client, analysis):
    response = client.get(f"{BASE}/{analysis['id']}/export")
    assert response.status_code == 200, response.text
    return response.json()


def computed(analysis):
    """Everything derived from the input. The ID and creation time differ per import."""
    return {k: v for k, v in analysis.items() if k not in ("id", "created_at")}


# --- end to end ---------------------------------------------------------------


def test_import_retrieve_compare_export_flow(client):
    first = import_records(client, history(), name="Mine", description="Daily plays")
    second = import_records(client, history(artists=("Alpha", "Delta")), name="Theirs")

    assert client.get(f"{BASE}/{first['id']}").json() == first

    comparison = compare(client, first, second)
    assert comparison["left"] == first
    assert comparison["right"] == second
    assert 0 < comparison["similarity"]["artist"] < 1

    exported = export(client, first)
    assert exported["analysis"] == first
    for key in ("listening_stats", "diversity_report", "music_dna"):
        assert exported[key] == first[key]
    vector = exported["profile_vector"]
    assert vector["plays"] == 40
    assert len(vector["vector"]) == len(vector["feature_names"])
    assert len(vector["vector"]) == first["profile_vector_summary"]["vector_length"]
    assert exported["profile_vocabularies"]["artists"] == ["alpha", "beta", "gamma"]


@pytest.mark.parametrize("file_format", ["csv", "json"])
def test_sample_files_round_trip(client, file_format):
    content = (ROOT / "data" / "samples" / f"listening_history_sample.{file_format}").read_text()

    response = client.post(
        f"{BASE}/import", json={"file_content": content, "file_format": file_format}
    )

    assert response.status_code == 201, response.text
    analysis = response.json()["analysis"]
    assert client.get(f"{BASE}/{analysis['id']}").json() == analysis
    assert export(client, analysis)["analysis"] == analysis


def test_analysis_persists_across_restart(database_url):
    with TestClient(app) as first_run:
        analysis = import_records(first_run, history(), name="Kept")
        exported = export(first_run, analysis)

    with TestClient(app) as second_run:
        assert second_run.get(f"{BASE}/{analysis['id']}").json() == analysis
        again = export(second_run, analysis)

    exported.pop("exported_at")
    again.pop("exported_at")
    assert again == exported


def test_source_platform_default_is_applied_and_persisted(client):
    records = history(plays=3)
    for record in records:
        del record["source_platform"]

    analysis = import_records(client, records, source_platform="Last.fm")

    vocabulary = export(client, analysis)["profile_vocabularies"]["artists"]
    assert vocabulary == ["alpha", "beta", "gamma"]


# --- comparison ---------------------------------------------------------------


@pytest.mark.parametrize("artist_count", [1, 3, 7])
def test_identical_histories_have_similarity_one(client, artist_count):
    """Seven equally played artists give a raw cosine just above 1."""
    artists = tuple(f"Artist {i}" for i in range(artist_count))
    analysis = import_records(client, history(plays=7 * artist_count, artists=artists))

    similarity = compare(client, analysis, analysis)["similarity"]

    for value in similarity.values():
        assert value == pytest.approx(1.0)
        assert value <= 1.0


def test_disjoint_histories_have_similarity_zero(client):
    left = import_records(client, history())
    right = import_records(
        client, history(artists=("Delta",), genres=("Jazz",), prefix="Other")
    )

    similarity = compare(client, left, right)["similarity"]

    assert similarity == {"artist": 0.0, "genre": 0.0, "track": 0.0}


def test_comparison_is_symmetric(client):
    left = import_records(client, history())
    right = import_records(client, history(plays=25, artists=("Alpha", "Delta")))

    forward = compare(client, left, right)["similarity"]
    backward = compare(client, right, left)["similarity"]

    assert forward == pytest.approx(backward)


# --- insufficient data --------------------------------------------------------


def test_short_history_reports_insufficient_music_dna(client):
    analysis = import_records(client, history(plays=MIN_PLAYS - 1))

    for source in (client.get(f"{BASE}/{analysis['id']}").json(), export(client, analysis)):
        dimensions = source["music_dna"]["dimensions"]
        assert set(dimensions) == DIMENSIONS
        for dimension in dimensions.values():
            assert dimension["status"] == "insufficient_data"
            assert dimension["score"] is None
            assert str(MIN_PLAYS) in dimension["reason"]


def test_minimum_plays_produces_scores(client):
    analysis = import_records(client, history(plays=MIN_PLAYS))

    for dimension in analysis["music_dna"]["dimensions"].values():
        assert dimension["status"] == "ok", dimension["reason"]
        assert 0 <= dimension["score"] <= 100


def test_insufficiency_is_reported_per_dimension(client):
    records = history(plays=MIN_PLAYS)
    for i, record in enumerate(records):
        record["timestamp"] = (START + timedelta(minutes=5 * i)).isoformat()

    dimensions = import_records(client, records)["music_dna"]["dimensions"]

    assert dimensions["loyalty"]["status"] == "ok"
    for name in ("discovery", "consistency", "exploration"):
        assert dimensions[name]["status"] == "insufficient_data"
        assert "days of history" in dimensions[name]["reason"]


# --- reproducibility ----------------------------------------------------------


def test_reimport_gives_identical_results(client):
    records = history()
    first = import_records(client, records)
    second = import_records(client, records)

    assert first["id"] != second["id"]
    assert computed(first) == computed(second)

    first_export, second_export = export(client, first), export(client, second)
    for key in (
        "listening_stats", "diversity_report", "music_dna",
        "profile_vector", "profile_vocabularies",
    ):
        assert first_export[key] == second_export[key]


def test_row_order_does_not_change_results(client):
    records = history()

    forward = import_records(client, records)
    backward = import_records(client, list(reversed(records)))

    assert computed(forward) == computed(backward)
    assert export(client, forward)["profile_vector"] == export(client, backward)["profile_vector"]


def test_results_do_not_depend_on_hash_seed():
    """Guards against set or dict iteration order leaking into the output."""
    script = """
import json, sys
from backend.app.services.analysis import build_export, import_analysis
summary, records, _ = import_analysis(sys.stdin.read(), "json")
result = build_export(summary, records).model_dump(mode="json")
for key in ("exported_at", "analysis"):
    del result[key]
print(json.dumps(result))
"""
    outputs = {
        subprocess.run(
            [sys.executable, "-c", script],
            input=json.dumps(history()),
            capture_output=True,
            text=True,
            check=True,
            cwd=ROOT,
            env={**os.environ, "PYTHONHASHSEED": seed},
        ).stdout
        for seed in ("1", "2")
    }

    assert len(outputs) == 1
