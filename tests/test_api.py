"""API tests for SoNora: status codes, input limits and error handling."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app.api import analyses as analyses_api
from backend.app.api import listening_history as history_api
from backend.app.main import app

IMPORT_URL = "/api/v1/analyses/import"
UPLOAD_URL = "/api/v1/listening-history/upload"
HEADER = "track_title,artist_name,timestamp,source_platform\n"
CSV = HEADER + "Song,Artist,2024-01-01T12:00:00Z,Spotify\n"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SONORA_DATABASE_URL", f"sqlite:///{tmp_path / 'api.db'}")
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def small_limit(monkeypatch):
    """Shrink the upload limits so boundary tests stay fast."""
    monkeypatch.setattr(analyses_api, "MAX_UPLOAD_BYTES", 500)
    monkeypatch.setattr(analyses_api, "MAX_BODY_BYTES", 2000)
    monkeypatch.setattr(history_api, "MAX_UPLOAD_BYTES", 500)


def import_body(content=CSV, file_format="csv", **extra):
    return {"file_content": content, "file_format": file_format, **extra}


# --- existing routes ----------------------------------------------------------


@pytest.mark.parametrize("path", ["/health", "/api/v1/health"])
def test_health(client, path):
    response = client.get(path)

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_listening_history_upload_still_works(client):
    response = client.post(UPLOAD_URL, files={"file": ("h.csv", CSV, "text/csv")})

    assert response.status_code == 200
    assert response.json()["audit"]["accepted_rows"] == 1


def test_upload_rejects_unsupported_extension(client):
    response = client.post(UPLOAD_URL, files={"file": ("h.txt", CSV, "text/plain")})

    assert response.status_code == 415


def test_upload_rejects_oversized_file(client, small_limit):
    response = client.post(UPLOAD_URL, files={"file": ("h.csv", "a" * 501, "text/csv")})

    assert response.status_code == 413


# --- import validation --------------------------------------------------------


def test_import_returns_created(client):
    response = client.post(IMPORT_URL, json=import_body(name="One play"))

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "success"
    assert body["analysis"]["name"] == "One play"
    assert body["analysis"]["plays_used"] == 1
    assert body["ingest_result"]["audit"]["accepted_rows"] == 1


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"file_format": "csv"},
        {"file_content": CSV},
        {"file_content": CSV, "file_format": "xml"},
        {"file_content": None, "file_format": "csv"},
    ],
)
def test_import_rejects_bad_request_shape(client, body):
    assert client.post(IMPORT_URL, json=body).status_code == 422


def test_import_rejects_non_json_body(client):
    response = client.post(
        IMPORT_URL, content=b"not json", headers={"content-type": "application/json"}
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "content,file_format",
    [
        ("", "csv"),
        ("foo,bar\n1,2\n", "csv"),
        (HEADER, "csv"),
        (HEADER + "Song,Artist,not-a-date,Spotify\n", "csv"),
        (HEADER + '"' + "a" * 200_000 + '",b,2024-01-01T00:00:00Z,x\n', "csv"),
        (HEADER + "a\x00,b,2024-01-01T00:00:00Z,x\n", "csv"),
        ("{not json", "json"),
        ('{"other": []}', "json"),
        ("[]", "json"),
        ("[" * 100_000 + "]" * 100_000, "json"),
        ('[{"track":"a","artist":"b","platform":"x","ts":1' + "0" * 400 + "}]", "json"),
        ('[{"track":"a","artist":"b","platform":"x","ts":"0001-01-01T00:00:00+05:00"}]', "json"),
    ],
    ids=[
        "empty", "missing-columns", "header-only", "all-rows-invalid", "huge-csv-field",
        "nul-byte", "malformed-json", "wrong-json-shape", "empty-list", "deeply-nested",
        "huge-integer", "out-of-range-date",
    ],
)
def test_import_rejects_unusable_file(client, content, file_format):
    response = client.post(IMPORT_URL, json=import_body(content, file_format))

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)


@pytest.mark.parametrize("field", ["file_content", "name", "description"])
def test_import_rejects_lone_surrogates(client, field):
    body = json.dumps(import_body(**{field: "\ud800"}))

    response = client.post(IMPORT_URL, content=body, headers={"content-type": "application/json"})

    assert response.status_code == 422


# --- size limits --------------------------------------------------------------


def test_import_rejects_oversized_file_at_real_limit(client):
    content = "a" * (history_api.MAX_UPLOAD_BYTES + 1)

    response = client.post(IMPORT_URL, json=import_body(content))

    assert response.status_code == 413


def test_import_limit_counts_bytes_not_characters(client, small_limit):
    content = "é" * 251  # 251 characters, 502 bytes

    assert client.post(IMPORT_URL, json=import_body(content)).status_code == 413


def test_import_accepts_file_exactly_at_limit(client, small_limit):
    content = HEADER + "S" * (500 - len(HEADER) - len(",A,2024-01-01,x")) + ",A,2024-01-01,x"
    assert len(content) == 500

    assert client.post(IMPORT_URL, json=import_body(content)).status_code == 201


def test_import_rejects_oversized_body(client, small_limit):
    response = client.post(IMPORT_URL, json=import_body(description="d" * 3000))

    assert response.status_code == 413


def test_import_rejects_oversized_chunked_body(client, small_limit):
    """Without Content-Length the limit has to apply while the body streams in."""
    chunks = (b"x" * 600 for _ in range(10))

    response = client.post(IMPORT_URL, content=chunks, headers={"content-type": "application/json"})

    assert response.status_code == 413


# --- missing and malformed IDs ------------------------------------------------


@pytest.mark.parametrize("suffix", ["", "/export"])
def test_unknown_analysis_returns_404(client, suffix):
    missing = uuid.uuid4()

    response = client.get(f"/api/v1/analyses/{missing}{suffix}")

    assert response.status_code == 404
    assert str(missing) in response.json()["detail"]


@pytest.mark.parametrize("missing_side", ["left_analysis_id", "right_analysis_id"])
def test_compare_with_unknown_analysis_returns_404(client, missing_side):
    existing = client.post(IMPORT_URL, json=import_body()).json()["analysis"]["id"]
    body = {"left_analysis_id": existing, "right_analysis_id": existing}
    body[missing_side] = str(uuid.uuid4())

    response = client.post("/api/v1/analyses/compare", json=body)

    assert response.status_code == 404
    assert body[missing_side] in response.json()["detail"]


@pytest.mark.parametrize("suffix", ["", "/export"])
def test_malformed_analysis_id_returns_422(client, suffix):
    assert client.get(f"/api/v1/analyses/not-a-uuid{suffix}").status_code == 422


def test_compare_rejects_malformed_ids(client):
    response = client.post(
        "/api/v1/analyses/compare",
        json={"left_analysis_id": "1", "right_analysis_id": "2"},
    )

    assert response.status_code == 422

# --- recommendations ----------------------------------------------------------

def test_recommendations_are_deterministic_and_exported_in_recap(tmp_path, monkeypatch):
    monkeypatch.setenv("SONORA_DATABASE_URL", f"sqlite:///{tmp_path / 'recommendations.db'}")
    body = {
        "file_format": "csv",
        "file_content": (
            "track_title,artist_name,timestamp,genre,source_platform\n"
            "Song,Artist,2024-01-01T12:00:00Z,Rock,Spotify\n"
        ),
    }
    with TestClient(app) as client:
        imported = client.post(IMPORT_URL, json=body)
        assert imported.status_code == 201
        analysis_id = imported.json()["analysis"]["id"]
        first = client.get(f"/api/v1/analyses/{analysis_id}/recommendations")
        second = client.get(f"/api/v1/analyses/{analysis_id}/recommendations")
        assert first.status_code == second.status_code == 200
        assert first.json() == second.json()
        payload = first.json()
        assert payload["analysis_id"] == analysis_id
        assert payload["history_analytics"]
        assert payload["new_genre_trends"]
        assert all(item["kind"] == "history_analytics" for item in payload["history_analytics"])
        assert all(item["kind"] == "new_genre_trend" for item in payload["new_genre_trends"])
        assert any("sparse" in item["novelty_label"] for item in payload["new_genre_trends"])
        assert all(item["reason"] and item["evidence"] for item in payload["new_genre_trends"])
        exported = client.get(f"/api/v1/analyses/{analysis_id}/export")
        assert exported.status_code == 200
        assert exported.json()["recap"]["recommendations"]["history_analytics"] == payload["history_analytics"]


def test_recommendations_missing_analysis_returns_404(tmp_path, monkeypatch):
    monkeypatch.setenv("SONORA_DATABASE_URL", f"sqlite:///{tmp_path / 'recommendations.db'}")
    missing = uuid.uuid4()
    with TestClient(app) as client:
        response = client.get(f"/api/v1/analyses/{missing}/recommendations")
    assert response.status_code == 404
    assert str(missing) in response.json()["detail"]
