// Mirrors backend/app/schemas/analysis.py and backend/app/ml/metrics.py as serialized by FastAPI.

export interface Streak {
  length: number
  start: string | null
  end: string | null
}

export interface RankedArtist {
  artist_name: string
  plays: number
}

export interface RankedTrack {
  artist_name: string
  track_title: string
  plays: number
}

export interface ListeningStats {
  total_plays: number
  unique_tracks: number
  unique_artists: number
  first_play: string | null
  last_play: string | null
  total_listening_ms: number
  plays_with_duration: number
  plays_missing_duration: number
  average_duration_ms: number | null
  longest_streak: Streak | null
  current_streak: Streak
  plays_by_hour: Record<string, number>
  plays_by_weekday: Record<string, number>
  plays_by_month: Record<string, number>
  top_artists: RankedArtist[]
  top_tracks: RankedTrack[]
}

export interface EntropyResult {
  plays: number
  distinct: number
  entropy: number
  normalized: number | null
}

export interface DiversityReport {
  artists: EntropyResult
  genres: EntropyResult
  known_genre_plays: number
  unknown_genre_plays: number
  unknown_genre_share: number | null
}

export interface FeatureBreakdown {
  name: string
  description: string
  raw_value: number | null
  normalized_value: number | null
  base_weight: number
  applied_weight: number
  contribution: number
  available: boolean
  unavailable_reason: string | null
}

export type DimensionName = 'discovery' | 'loyalty' | 'diversity' | 'consistency' | 'exploration'

export interface DimensionScore {
  name: DimensionName
  status: 'ok' | 'insufficient_data'
  score: number | null
  formula: string | null
  features: FeatureBreakdown[]
  window_start: string | null
  window_end: string | null
  plays_used: number
  reason: string | null
}

export interface MusicDNA {
  as_of: string | null
  window_days: number | null
  window_start: string | null
  window_end: string | null
  plays_used: number
  dimensions: Record<DimensionName, DimensionScore>
}

export interface AnalysisSummary {
  id: string
  name: string | null
  description: string | null
  created_at: string
  plays_used: number
  window_start: string | null
  window_end: string | null
  listening_stats: ListeningStats
  diversity_report: DiversityReport
  music_dna: MusicDNA
  profile_vector_summary: {
    vector_length?: number
    scalar_features_count?: number
    vocabulary_sizes?: { artists: number; genres: number; tracks: number }
  }
}

export interface RowIssue {
  row: number
  reason: string
}

export interface IngestAudit {
  source_format: 'csv' | 'json'
  duplicate_window_seconds: number
  total_rows: number
  accepted_rows: number
  exact_duplicates_dropped: number
  likely_duplicates_flagged: number
  rejected_rows: number
  modified_rows: number
  rejections: RowIssue[]
  modified: { row: number; changes: string[] }[]
}

export interface ImportResponse {
  analysis: AnalysisSummary
  ingest_result: { audit: IngestAudit }
  status: string
  message: string | null
}

export interface SimilarityScores {
  artist: number
  genre: number
  track: number
}

export interface AnalysisComparison {
  left: AnalysisSummary
  right: AnalysisSummary
  similarity: SimilarityScores
  compared_at: string
}

export interface Recommendation {
  id: string
  kind: 'history_analytics' | 'new_genre_trend'
  title: string
  reason: string
  novelty_label: string
  evidence: string[]
  genre: string | null
}

export interface RecommendationsResponse {
  analysis_id: string
  history_analytics: Recommendation[]
  new_genre_trends: Recommendation[]
}

export interface ExportResponse {
  analysis: AnalysisSummary
  listening_stats: ListeningStats
  diversity_report: DiversityReport
  music_dna: MusicDNA
  profile_vector: {
    vector: number[]
    feature_names: string[]
    scalar_features: Record<string, number>
    frequency_vectors: Record<string, number[]>
    vocabularies: Record<string, string[]>
    plays: number
  }
  profile_vocabularies: { artists: string[]; genres: string[]; tracks: string[] }
  recap: Record<string, unknown>
  exported_at: string
}

export interface ImportParams {
  file_content: string
  file_format: 'csv' | 'json'
  name?: string
  description?: string
  source_platform?: string
}
