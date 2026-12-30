# SoNora

SoNora analyzes a Spotify or Last.fm listening-history export. It reports listening statistics, data-quality
findings, five Music DNA scores (0 to 100), and similarity between two profiles.

See [docs/architecture.md](docs/architecture.md) for the pipeline, thresholds and privacy notes.

## Project structure

```
sonoraproject/
├── backend/
│   ├── requirements.txt
│   └── app/
│       ├── main.py          # FastAPI app, CORS, lifespan (opens the database)
│       ├── api/             # Routers: health, listening_history, analyses
│       ├── schemas/         # Pydantic models: records, ingest audit, analyses
│       ├── services/
│       │   ├── preprocessor.py  # CSV/JSON parsing, validation, deduplication
│       │   ├── analysis.py      # Pipeline orchestration, comparison, export
│       │   └── db.py            # SQLAlchemy models and persistence
│       └── ml/
│           ├── metrics.py   # Listening stats, entropy, streaks, Music DNA
│           └── models.py    # Profile vectors, cosine similarity, clustering helpers
├── frontend/                # Next.js 14 (App Router), React 18, Tailwind, Recharts
│   ├── app/                 # page.tsx (home), dashboard/page.tsx
│   ├── components/          # Upload, audit, charts, Music DNA, compare, recap
│   └── lib/                 # Typed API client, types, formatters
├── tests/                   # pytest: metrics, models, preprocessor, schemas, API, integration
├── data/samples/            # Sample CSV and JSON exports
├── notebooks/               # Exploratory notebooks
└── docs/                    # Architecture notes
```

## Quick start

Run all commands from the repository root unless noted. Python 3.9 or newer is required. The
backend was tested with Python 3.9.6 and Node.js 26 with npm 11.

### Backend

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

pytest                                  # run the test suite
uvicorn backend.app.main:app --reload   # start the API on http://127.0.0.1:8000
```

The API docs are at http://127.0.0.1:8000/docs.

The database defaults to `./sonora.db`, created in the directory you start the server from. To use another
database, set `SONORA_DATABASE_URL` before starting, for example:

```bash
SONORA_DATABASE_URL=sqlite:////tmp/sonora-dev.db uvicorn backend.app.main:app --reload
```

### Frontend

The frontend expects the API at `http://localhost:8000`. To change this, copy `frontend/.env.example` to
`frontend/.env.local` and edit `NEXT_PUBLIC_API_URL`.

```bash
cd frontend
npm install
npm run dev      # development server on http://localhost:3000
npm run build    # production build; use `npm run start` to serve it
```

Open http://localhost:3000 and choose Get Started. Upload `data/samples/listening_history_sample.csv` to see
a profile.

## API endpoints

All routes are under `/api/v1` unless noted.

| Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|
| GET | `/health` | Liveness check (also `/api/v1/health`) | 200 | |
| GET | `/` | Service name and version | 200 | |
| POST | `/api/v1/listening-history/upload` | Parse and validate a file, without storing it | 200 | 415, 413, 422 |
| POST | `/api/v1/analyses/import` | Parse, analyze and store a file. Body is JSON with `file_content`, `file_format` and optional `name`, `description`, `source_platform` | 201 | 413, 422 |
| GET | `/api/v1/analyses/{analysis_id}` | Stored analysis summary | 200 | 404, 422 |
| GET | `/api/v1/analyses/{analysis_id}/export` | Summary plus full statistics, profile vector and vocabularies | 200 | 404, 422 |
| POST | `/api/v1/analyses/compare` | Cosine similarity of two stored analyses. Body: `left_analysis_id`, `right_analysis_id` | 200 | 404, 422 |

Placeholder routes return 501 and are not implemented: `GET` and `POST /api/v1/listening-history/`
and `POST /api/v1/listening-history/batch`.

The upload limit is 10 MB. The analyses routes also cap the whole request body at about 30 MB, because JSON
escaping can inflate the file.

## Development notes

- Run tests from the repository root. A pytest run should report no warnings.
- Read `docs/architecture.md` before you change thresholds or the duplicate window. Both affect stored results.
- `SONORA_DATABASE_URL` is read at startup. The database file is git-ignored (`*.db`).
- The API has no authentication, and CORS allows every origin. Do not expose it to a network you do not control.
