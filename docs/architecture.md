# SoNora architecture

SoNora turns a Spotify or Last.fm export into stored analysis results. The frontend shows those results and
can compare profiles. This document covers the data flow, the thresholds that gate results, and the privacy
behavior.

## Pipeline

```
file (CSV / JSON)
   │
   ▼
1. Ingestion         services/preprocessor.py    parse → normalize → validate → deduplicate
   │  IngestResult: records, likely duplicates, audit
   ▼
2. Metrics           ml/metrics.py              listening stats, entropy, streaks, Music DNA
   │
   ▼
3. Profile vectors   ml/models.py               play-share vectors over shared vocabularies;
   │                                            cosine similarity (scikit-learn is used only by
   │                                            the clustering helpers, which the API does not call)
   ▼
4. Orchestration     services/analysis.py       runs 2 and 3, builds AnalysisSummary and exports
   │
   ▼
5. Persistence       services/db.py             SQLAlchemy 2.0; one `analyses` table; JSON columns
   │
   ▼
6. API               api/analyses.py            FastAPI routes under /api/v1/analyses
   │
   ▼
7. Frontend          frontend/                  Next.js client: upload, charts, Music DNA,
                                                 compare, recap; talks to the API with fetch
```

### 1. Ingestion

- Each row maps to canonical fields through a set of accepted column names, such as `artist`, `artistname` or
  `master_metadata_album_artist_name`. Column names are case-insensitive.
- Timestamps accept ISO 8601, epoch seconds and epoch milliseconds. Naive timestamps are read as UTC.
- A zero duration is treated as missing. Durations over 24 hours are rejected.
- Rows that fail validation are rejected with a reason code. Raw values never enter the audit.
- Exact duplicates (every normalized field equal) are dropped. Likely duplicates (same artist, track and
  platform within 30 seconds of the last kept play) are flagged and left out of the analysis.

Rejection reasons: `invalid_row`, `missing_required_field:<field>`, `missing_source_platform`,
`malformed_timestamp`, `timestamp_out_of_range`, `malformed_duration`, `impossible_duration`,
`schema_error:<field>`.

### 2. Metrics and Music DNA

`ml/metrics.py` is pure. It has no I/O and returns dataclasses.

- **Listening stats:** totals, top 10 artists and tracks, plays by UTC hour, weekday and month, longest and
  current streaks. A missing duration is excluded from duration sums and averages. It is never counted as zero.
- **Diversity:** Shannon entropy in nats over artist plays, and over known genres. Normalized entropy is
  H / ln K.
- **Music DNA:** five dimensions, each a weighted sum of features normalized to [0, 1] and scaled to 0 to 100.

| Dimension | Features (base weight) |
|---|---|
| Discovery | track novelty (0.6), late-artist share (0.4) |
| Loyalty | top-artist share (0.5), top-5 track share (0.5) |
| Diversity | artist entropy (0.6), genre entropy (0.4) |
| Consistency | active-day ratio (0.5), hour concentration (0.25), weekday concentration (0.25) |
| Exploration | artist rate per week (0.5), genre breadth (0.5) |

When a feature is unavailable, the remaining weights are rescaled to sum to 1, and the breakdown records the
exclusion. The API returns the formula and each feature's raw and normalized value, so a score can be checked
by hand.

### 3. Profile vectors and comparison

`build_profile_vector` creates one vector per profile. It has scalar features (play counts, duration statistics,
entropy, the five DNA scores) and three frequency blocks: artist share, genre share and track share.
`compare_analyses` builds one shared vocabulary from both profiles. It then computes cosine similarity for the
artist, genre and track blocks separately. Results are clipped to 1.0 to absorb floating-point error.

Cosine similarity compares proportions, not volume. Two profiles with the same artist mix and different play
counts score 1.0.

## Thresholds

These values live in `ml/metrics.py` and `services/preprocessor.py`. Changing them changes stored results for
new imports. Existing analyses keep the values they were computed with.

| Threshold | Value | Applies to |
|---|---|---|
| Minimum plays | 20 | All five dimensions |
| Minimum span, Discovery and Exploration | 7 days | Discovery, Exploration |
| Minimum span, Consistency | 14 days | Consistency |
| Minimum distinct artists | 2 | Diversity (artist entropy) |
| Minimum known-genre coverage | 50% of plays | Diversity (genre), Exploration (genre) |
| Minimum distinct known genres | 2 (entropy), 1 (breadth) | Diversity, Exploration |
| Duplicate window | 30 seconds | Likely-duplicate flagging |
| Upload size | 10 MB | Import and upload routes |
| Earliest accepted timestamp | 1 January 1990 UTC | Ingestion |
| Future tolerance | 1 day | Ingestion |
| Maximum duration | 24 hours | Ingestion |

When a dimension misses a threshold, the API still returns it, with `status: "insufficient_data"`, `score: null`
and a `reason` that names the missing requirement. The frontend shows that reason. The API does not return
a score it cannot support.

## Storage

One table, `analyses`:

- Summary columns: `id` (UUID string), `name`, `description`, `created_at`, `plays_used`, `window_start`,
  `window_end`.
- JSON columns: `listening_stats`, `diversity_report`, `music_dna`, `profile_vector_summary`, and `raw_records`.

`raw_records` holds every accepted play, so export and comparison can rebuild the profile vector. Comparison
and export read the stored records, and they do not re-parse the original file.

The database URL comes from `SONORA_DATABASE_URL` and defaults to `sqlite:///./sonora.db`. `init_db` runs
`create_all` at startup. The schema has no migration tool, so a schema change needs a manual migration.

Timestamps are stored in UTC. SQLite drops time zone information, so the service restores UTC when it reads
them back.

## Privacy

- **Stored data.** Each import stores every accepted play, including track titles, artist names, timestamps
  and any genre or track ID. The raw file itself is not stored, but the parsed records are. Rejected rows are
  not stored, and the audit contains only row numbers and reason codes.
- **Deletion.** The service layer has a `delete_analysis` function, but no HTTP route exposes it. Stored
  analyses stay in the database until someone deletes the database file or the row.
- **Access control.** The API has no authentication. Anyone who knows an analysis UUID can read its summary,
  export and comparison. UUIDs are random, so they are hard to guess, but they are not a secret you can rely
  on if they leak. Do not expose the API on a shared network.
- **CORS.** The API allows all origins with credentials. This suits local development only.
- **Frontend storage.** The browser stores the list of imported profile IDs and names in `localStorage`. It
  keeps no file contents and no analysis results. The audit banner exists only for the current visit.
- **Third parties.** The frontend loads no third-party scripts or analytics. Next.js downloads the Inter font
  at build time, and serves it from the app at runtime.
- **Interpretation.** Music DNA scores describe patterns in one file. They are not a judgement of taste or of
  a person.

## Known limits

- No authentication, authorization or per-user data separation.
- No endpoint lists stored analyses, and no endpoint deletes them.
- The listening-history `GET` and `POST` placeholders return 501.
- Clustering helpers exist in `ml/models.py` but the API does not use them.
- The frontend stores profile IDs in the browser, so a profile can appear in one browser and not another.
