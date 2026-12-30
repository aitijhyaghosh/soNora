export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return 'n/a'
  const totalMinutes = Math.round(ms / 60000)
  if (totalMinutes < 1) return `${Math.round(ms / 1000)}s`
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  if (hours >= 48) return `${(ms / 3_600_000).toFixed(0)} h`
  return hours > 0 ? `${hours}h ${minutes}m` : `${minutes}m`
}

export function formatTrackLength(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return 'n/a'
  const seconds = Math.round(ms / 1000)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

/** Dates are always shown in UTC so server and browser render the same text. */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return 'n/a'
  // The API sends some UTC timestamps without a zone suffix. Treat those as UTC.
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/i.test(iso)
  const date = new Date(iso.length === 10 ? `${iso}T00:00:00Z` : hasZone ? iso : `${iso}Z`)
  if (Number.isNaN(date.getTime())) return 'n/a'
  return date.toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric', timeZone: 'UTC' })
}

export function formatWindow(start: string | null, end: string | null): string {
  if (!start || !end) return 'No plays'
  const a = formatDate(start)
  const b = formatDate(end)
  return a === b ? a : `${a} to ${b}`
}

export const formatNumber = (n: number) => n.toLocaleString('en-US')

export const formatPercent = (fraction: number, digits = 0) => `${(fraction * 100).toFixed(digits)}%`

export function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text
}

export function displayName(a: { id: string; name: string | null }): string {
  return a.name?.trim() || `Profile ${a.id.slice(0, 8)}`
}

export function hourLabel(hour: number): string {
  return `${String(hour).padStart(2, '0')}:00`
}

const REASONS: Record<string, string> = {
  invalid_row: 'Row is not an object',
  missing_source_platform: 'No platform in the row and no default platform given',
  malformed_timestamp: 'Timestamp could not be read',
  timestamp_out_of_range: 'Timestamp before 1990 or in the future',
  malformed_duration: 'Duration is not a number',
  impossible_duration: 'Duration is negative or longer than 24 hours',
}

export function describeReason(code: string): string {
  if (code.startsWith('missing_required_field:')) return `Missing ${code.split(':')[1]}`
  if (code.startsWith('schema_error:')) return `Invalid ${code.split(':')[1]}`
  return REASONS[code] ?? code
}
