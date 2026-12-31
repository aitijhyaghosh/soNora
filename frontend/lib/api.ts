import type {
  AnalysisComparison,
  AnalysisSummary,
  ExportResponse,
  ImportParams,
  ImportResponse,
  RecommendationsResponse,
} from './types'

export const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')

/** Largest file the backend accepts. Keep in sync with MAX_UPLOAD_BYTES. */
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024

export class ApiError extends Error {
  status: number | null
  constructor(message: string, status: number | null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function describe(res: Response): Promise<string> {
  let detail: unknown
  try {
    detail = (await res.json())?.detail
  } catch {
    detail = undefined
  }
  if (typeof detail === 'string' && detail) {
    if (res.status === 413) return `The file is too large. The limit is ${MAX_UPLOAD_BYTES / 1024 / 1024} MB.`
    return detail
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => {
        const where = (d.loc ?? []).slice(1).join('.')
        return where ? `${where}: ${d.msg}` : String(d.msg)
      })
      .join('; ')
  }
  if (res.status === 413) return `The file is too large. The limit is ${MAX_UPLOAD_BYTES / 1024 / 1024} MB.`
  if (res.status >= 500) return 'The server hit an unexpected error. Try again, and check the backend logs if it persists.'
  return `Request failed with status ${res.status}.`
}

async function request<T>(path: string, body?: unknown, method?: 'GET' | 'POST' | 'DELETE'): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}/api/v1${path}`, {
      method: method ?? (body === undefined ? 'GET' : 'POST'),
      // A Content-Type header on GET would force a CORS preflight for nothing.
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(`Cannot reach the SoNora API at ${API_BASE}. Check that the backend is running.`, null)
  }
  if (!res.ok) throw new ApiError(await describe(res), res.status)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export const importAnalysis = (params: ImportParams) => request<ImportResponse>('/analyses/import', params)

export const getAnalysis = (id: string) => request<AnalysisSummary>(`/analyses/${id}`)

export const compareAnalyses = (left: string, right: string) =>
  request<AnalysisComparison>('/analyses/compare', { left_analysis_id: left, right_analysis_id: right })

export const exportAnalysis = (id: string) => request<ExportResponse>(`/analyses/${id}/export`)

export const getRecommendations = (id: string) => request<RecommendationsResponse>(`/analyses/${id}/recommendations`)

export const deleteAnalysis = (id: string) => request<void>(`/analyses/${id}`, undefined, 'DELETE')
