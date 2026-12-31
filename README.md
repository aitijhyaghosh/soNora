# SoNora

SoNora is a music behavior intelligence application for turning personal listening-history exports into clear, explainable patterns. It ingests Spotify, Last.fm, and compatible CSV/JSON exports; audits data quality; calculates listening analytics and five Music DNA dimensions; compares stored profiles; and produces deterministic recommendations.

The frontend uses a calm baby-pink and white visual system. The dashboard opens on Overview when an analysis is available, uses a single Menu drawer for navigation, offers a compact Upload action in Overview, and supports deleting the current stored profile after confirmation.

> **Privacy and deployment:** SoNora stores accepted listening records in its local SQLAlchemy database. The API currently has no authentication and allows all CORS origins, so use it locally or place it behind appropriate access controls before exposing it to a network.

## Key features

### File ingestion and audit

- Drag-and-drop or file-picker upload from the Next.js dashboard.
- CSV and JSON validation based on the filename extension, including a window-level drag/drop guard so files do not open in the browser.
- Spotify extended-history and Last.fm-style field aliases, plus canonical field names.
- Optional default platform for rows that do not contain a platform value.
- Row-level validation for required fields, timestamps, durations, source platform and schema values.
- UTC normalization for ISO timestamps and epoch seconds/milliseconds.
- Exact duplicate removal and likely-duplicate flagging.
- Audit results for accepted rows, exact duplicates, likely duplicates, rejected rows and normalization changes.
- Uploads are limited to 10 MB. The analysis import route also limits the complete JSON request body to approximately 30 MB to account for JSON escaping overhead.

### Overview and profile management

- Overview-first dashboard for the selected stored analysis.
- Profile switching through the Menu drawer.
- Empty state with a prominent Upload action when no profile is selected.
- Compact Upload button in the Overview header.
- Delete action for the current profile, with confirmation, database deletion, local state cleanup and selection of the next available profile.
- Top artists, top tracks, listening duration, streaks and temporal charts by UTC hour, weekday and month.

### Music DNA and analytics

- Five explainable dimensions scored from 0 to 100:
  - Discovery
  - Loyalty
  - Diversity
  - Consistency
  - Exploration
- Radar visualization and individual score cards.
- Formula and feature tooltips.
- Explicit insufficient-data states when a dimension misses its threshold.
- Listening statistics, entropy-based diversity metrics, duration summaries and streak calculations.

### Profile comparison

- Comparison of two stored analyses through the Menu drawer.
- Cosine similarity across artist, genre and track play-share vectors.
- Shared vocabularies make the compared vector dimensions consistent.
- Side-by-side profile statistics and Music DNA overlay.

### Recommendation engine

- Deterministic recommendations based on the stored profile's top artists, top tracks, peak UTC listening hours, streaks and Music DNA scores.
- Separate new-genre trend recommendations from the curated catalog at `backend/app/data/trend_genres.json`.
- Genre picks prioritize genres absent from or lightly represented in the history and include novelty labels, evidence and human-readable reasons.
- Sparse genre metadata receives an explicit exploratory fallback.

### Recap export and print

- Recap view loads the analysis export from the backend.
- The recap includes a shareable poster-style card with top artists, top tracks, listening totals and Music DNA scores.
- `Print or save as PDF` opens the browser print flow.
- `Download data (JSON)` downloads the complete export payload.
- Export responses include a recommendation summary under `recap.recommendations`.

## Tech stack and architecture

### Frontend

- Next.js 14 App Router
- React 18
- TypeScript
- Tailwind CSS
- Recharts for charts and radar visualizations
- Framer Motion is installed in the frontend dependencies; the current UI uses CSS transitions and a small CSS fade animation.

### Backend

- FastAPI 0.115
- Pydantic 2.9 for request and response validation
- SQLAlchemy 2.0 with SQLite by default
- Uvicorn for serving the API
- `python-multipart` for the existing multipart listening-history upload route

### ML and analytics

- NumPy and pandas are installed for numerical and data-processing support.
- scikit-learn provides profile-modeling utilities, including deterministic K-Means clustering helpers and scaling utilities in `backend/app/ml/models.py`.
- The API comparison flow uses the profile-vector cosine-similarity helpers. The API does not currently expose a clustering route.

### Data flow

```text
CSV / JSON export
      │
      ▼
frontend UploadPanel
  extension check, size check, drag/drop protection
      │  POST /api/v1/analyses/import
      ▼
FastAPI analyses router
      │
      ▼
services/preprocessor.py
  parse → normalize → validate → sort → deduplicate → audit
      │
      ▼
services/analysis.py
  listening stats → diversity → Music DNA → profile vector
      │
      ├── save summary and accepted raw records
      ▼
SQLAlchemy / SQLite (services/db.py)
      │
      ▼
FastAPI analysis routes
  retrieve → compare → recommendations → export/delete
      │
      ▼
Next.js dashboard
  Overview → Music DNA → Compare → Recommendations → Recap
```

## Repository structure

```text
sonoraproject/
├── README.md
├── .gitignore
├── backend/
│   ├── requirements.txt
│   └── app/
│       ├── main.py                    # FastAPI app, CORS and database lifespan
│       ├── api/
│       │   ├── __init__.py            # API router assembly
│       │   ├── health.py              # /health router
│       │   ├── listening_history.py   # upload and placeholder history routes
│       │   └── analyses.py             # import, retrieve, compare, delete, export
│       ├── data/
│       │   └── trend_genres.json      # curated new-genre recommendation catalog
│       ├── ml/
│       │   ├── __init__.py
│       │   ├── metrics.py              # stats, entropy, streaks and Music DNA
│       │   └── models.py               # profile vectors and ML helpers
│       ├── schemas/
│       │   ├── __init__.py
│       │   ├── analysis.py
│       │   ├── ingest.py
│       │   ├── listening_history.py
│       │   └── recommendations.py
│       └── services/
│           ├── __init__.py
│           ├── analysis.py              # analysis pipeline and export builder
│           ├── db.py                    # SQLAlchemy model and persistence
│           ├── preprocessor.py          # ingestion and audit logic
│           └── recommendations.py       # deterministic recommendations
├── data/
│   └── samples/
│       ├── listening_history_sample.csv
│       ├── listening_history_sample.json
│       ├── listening_history_rich_a.csv
│       └── listening_history_rich_b.json
├── docs/
│   ├── README.md
│   └── architecture.md
├── frontend/
│   ├── .env.example
│   ├── package.json
│   ├── package-lock.json
│   ├── next.config.js
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   ├── app/
│   │   ├── globals.css
│   │   ├── layout.tsx
│   │   ├── page.tsx
│   │   └── dashboard/
│   │       └── page.tsx
│   ├── components/
│   │   ├── AuditBanner.tsx
│   │   ├── Charts.tsx
│   │   ├── CompareView.tsx
│   │   ├── DnaPanel.tsx
│   │   ├── RecommendationsPanel.tsx
│   │   ├── RecapView.tsx
│   │   ├── UploadPanel.tsx
│   │   └── ui.tsx
│   └── lib/
│       ├── api.ts
│       ├── format.ts
│       └── types.ts
├── notebooks/
│   └── sonora_experiments.ipynb
└── tests/
    ├── __init__.py
    ├── test_api.py
    ├── test_integration.py
    ├── test_metrics.py
    ├── test_models.py
    ├── test_preprocessor.py
    └── test_schemas.py
```

## Local setup and running

Run backend commands from the repository root. Python 3.9 or newer is required by the current development setup.

### Backend environment

Create a virtual environment and install the pinned dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

Run the backend test suite:

```bash
/tmp/sonora-venv/bin/python -m pytest tests -q
```

If using the virtual environment created above, the equivalent command is:

```bash
python -m pytest tests -q
```

Start FastAPI from the repository root:

```bash
uvicorn backend.app.main:app --reload
```

The backend runs at `http://127.0.0.1:8000` by default. Interactive API documentation is available at:

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

The database defaults to `sqlite:///./sonora.db`, so starting the server from the repository root creates `sonora.db` at the repository root. Override it with `SONORA_DATABASE_URL`:

```bash
SONORA_DATABASE_URL=sqlite:////tmp/sonora-dev.db uvicorn backend.app.main:app --reload
```

### Frontend environment

The frontend reads `NEXT_PUBLIC_API_URL`. The checked-in example contains:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Create a local environment file when the backend runs somewhere else:

```bash
cp frontend/.env.example frontend/.env.local
```

Edit `frontend/.env.local` if needed. Do not commit that local file.

Install and run the frontend:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. To create and serve a production build:

```bash
npm run build
npm run start
```

## API reference

The API is mounted under `/api/v1` unless noted otherwise. The root health endpoint is also available at `/health`.

| Method | Path | Behavior | Typical success / errors |
|---|---|---|---|
| `GET` | `/` | Returns the service message, version and docs path. | `200` |
| `GET` | `/health` | Root liveness check. | `200` |
| `GET` | `/api/v1/health` | Versioned liveness check. | `200` |
| `GET` | `/api/v1/listening-history/` | Placeholder history retrieval route. | `501` currently |
| `POST` | `/api/v1/listening-history/` | Placeholder direct history insertion route. | `501` currently |
| `POST` | `/api/v1/listening-history/batch` | Placeholder batch insertion route. | `501` currently |
| `POST` | `/api/v1/listening-history/upload` | Multipart CSV/JSON preprocessing without storing an analysis. Uses the uploaded filename extension and optional `source_platform` form field. | `200`, `415`, `413`, `422` |
| `POST` | `/api/v1/analyses/import` | Parses JSON containing `file_format`, `file_content`, and optional `name`, `description` and `source_platform`; computes and stores an analysis. | `201`, `413`, `422` |
| `GET` | `/api/v1/analyses/{analysis_id}` | Returns an `AnalysisSummary` for a UUID. | `200`, `404`, `422` |
| `DELETE` | `/api/v1/analyses/{analysis_id}` | Permanently deletes the analysis and its stored raw records. | `204`, `404`, `422` |
| `POST` | `/api/v1/analyses/compare` | Compares two stored analyses using `left_analysis_id` and `right_analysis_id`. | `200`, `404`, `422` |
| `GET` | `/api/v1/analyses/{analysis_id}/recommendations` | Returns history/analytics recommendations and new-genre trend recommendations. | `200`, `404`, `422` |
| `GET` | `/api/v1/analyses/{analysis_id}/export` | Returns the analysis, full metrics, profile vector, vocabularies and a `recap` payload containing recommendation summaries. | `200`, `404`, `422` |

The analysis import request is JSON, not multipart:

```json
{
  "file_format": "csv",
  "file_content": "track_title,artist_name,timestamp,source_platform\nSong,Artist,2024-01-01T12:00:00Z,Spotify\n",
  "name": "My listening history",
  "description": "Optional description",
  "source_platform": "Optional default for rows without a platform"
}
```

There is no separate `/recap` API route. Recap data is provided by `GET /api/v1/analyses/{analysis_id}/export`, and the frontend turns that response into the print-ready recap card.

## Sample data and testing

The repository includes four samples:

| File | Contents |
|---|---|
| `data/samples/listening_history_sample.csv` | Small canonical CSV example. |
| `data/samples/listening_history_sample.json` | Small canonical JSON example. |
| `data/samples/listening_history_rich_a.csv` | Rich CSV data with enough history for charts and Music DNA, plus one exact duplicate, one likely duplicate and one invalid row for audit behavior. |
| `data/samples/listening_history_rich_b.json` | Rich JSON data with partial overlap for meaningful profile comparison. |

The dashboard accepts these files from the Upload view. The frontend sends the file contents to `/api/v1/analyses/import`; it does not upload directly to the filesystem.

Run all backend tests:

```bash
/tmp/sonora-venv/bin/python -m pytest tests -q
```

Run the frontend production validation from `frontend/`:

```bash
cd frontend
npm run build
```

The test suite covers metrics, profile models, preprocessing, schema validation, API behavior and integration flows including import, persistence, retrieval, comparison, export, insufficient-data Music DNA and deterministic reproducibility.

## Git and privacy notes

The root `.gitignore` excludes:

- Node dependencies and Next.js build output: `node_modules/`, `.next/`, `out/`, `dist/`, `build/`.
- Python caches, virtual environments and test/build metadata: `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.venv/`, `venv/`, `*.egg-info/`.
- Local environment files: `.env` and `.env.*`, while allowing checked-in `.env.example` files.
- Local SQLite files: `*.db`, `*.sqlite`, `*.sqlite3` and `sonora.db`.

Do not commit raw personal listening exports. They can contain detailed timestamps, artist and track histories, platform identifiers and other sensitive behavioral information. Use the provided synthetic/sample files for development, keep real exports outside the repository, and remove local database files when they are no longer needed.

The backend stores accepted normalized records in the `analyses.raw_records` JSON column so comparisons and exports can be reproduced. Rejected rows are not stored, but accepted rows remain in the local database until the analysis is deleted through the API or the database row/file is removed.
