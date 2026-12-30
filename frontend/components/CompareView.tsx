'use client'

import { useCallback, useEffect, useState } from 'react'
import { ApiError, compareAnalyses } from '@/lib/api'
import type { AnalysisComparison } from '@/lib/types'
import { displayName, formatNumber, formatPercent, formatWindow } from '@/lib/format'
import { DnaRadar, DIMENSIONS } from './DnaPanel'
import { Card, EmptyState, ErrorBanner, InfoTip, Skeleton } from './ui'

export interface ProfileRef {
  id: string
  name: string | null
}

function Meter({ label, value, note }: { label: string; value: number; note?: string }) {
  return (
    <div>
      <div className="flex justify-between text-sm">
        <span className="font-medium">{label}</span>
        <span className="tabular-nums">{note ?? formatPercent(value, 1)}</span>
      </div>
      <div className="mt-1 h-3 overflow-hidden rounded-full bg-pink-100" role="meter" aria-label={`${label} similarity`} aria-valuemin={0} aria-valuemax={1} aria-valuenow={value}>
        <div className="h-full rounded-full bg-accent" style={{ width: `${note ? 0 : value * 100}%` }} />
      </div>
    </div>
  )
}

function Select({ label, value, onChange, items }: { label: string; value: string; onChange: (v: string) => void; items: ProfileRef[] }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} className="w-full rounded-md border border-white/10 bg-white/[0.03] px-3 py-2 text-zinc-200 dark:border-white/10">
        {items.map((i) => (
          <option key={i.id} value={i.id} className="text-black">
            {displayName(i)}
          </option>
        ))}
      </select>
    </label>
  )
}

export default function CompareView({
  profiles,
  initialLeft,
  onGoUpload,
  onMissing,
}: {
  profiles: ProfileRef[]
  initialLeft: string | null
  onGoUpload: () => void
  /** Called when the API reports a stored profile no longer exists. */
  onMissing: (message: string) => void
}) {
  const [left, setLeft] = useState(initialLeft ?? profiles[0]?.id ?? '')
  const [right, setRight] = useState('')
  const [result, setResult] = useState<AnalysisComparison | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Keep both selections valid as profiles come and go, and avoid picking the same one twice.
  useEffect(() => {
    const ids = profiles.map((p) => p.id)
    const l = ids.includes(left) ? left : ids[0] ?? ''
    const r = ids.includes(right) && right !== l ? right : ids.find((id) => id !== l) ?? ''
    if (l !== left) setLeft(l)
    if (r !== right) setRight(r)
  }, [profiles, left, right])

  const run = useCallback(async () => {
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      setResult(await compareAnalyses(left, right))
    } catch (e) {
      const message = e instanceof ApiError ? e.message : 'Comparison failed.'
      setError(message)
      if (e instanceof ApiError && e.status === 404) onMissing(message)
    } finally {
      setLoading(false)
    }
  }, [left, right, onMissing])

  if (profiles.length < 2) {
    return (
      <EmptyState
        title="Import a second profile to compare"
        action={
          <button onClick={onGoUpload} className="rounded-lg bg-indigo-600 px-5 py-2 text-sm font-medium text-white hover:bg-indigo-700">
            Upload a file
          </button>
        }
      >
        Comparison needs two imported profiles, for example two people or two time periods.
      </EmptyState>
    )
  }

  const noGenre = result && (result.left.diversity_report.known_genre_plays === 0 || result.right.diversity_report.known_genre_plays === 0)

  return (
    <div className="space-y-6">
      <Card title="Compare two profiles" subtitle="Cosine similarity of play-share vectors. 100% means identical proportions, 0% means nothing in common.">
        <div className="grid items-end gap-4 md:grid-cols-3">
          <Select label="Profile A" value={left} onChange={setLeft} items={profiles} />
          <Select label="Profile B" value={right} onChange={setRight} items={profiles.filter((p) => p.id !== left)} />
          <button
            onClick={() => void run()}
            disabled={loading || !left || !right || left === right}
            className="rounded-lg bg-accent px-5 py-2.5 text-sm font-medium text-white shadow-lg shadow-accent/10 transition hover:bg-accent-strong disabled:opacity-50"
          >
            {loading ? 'Comparing…' : 'Compare'}
          </button>
        </div>
      </Card>

      {error && <ErrorBanner title="Comparison failed" message={error} onRetry={() => void run()} onDismiss={() => setError(null)} />}

      {loading && (
        <div className="grid gap-6 lg:grid-cols-2" aria-busy>
          <Skeleton className="h-56" />
          <Skeleton className="h-56" />
        </div>
      )}

      {result && !loading && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card
            title="Similarity"
            action={
              <InfoTip label="How similarity is computed">
                Each profile becomes a vector of play shares over a shared list of artists, genres or tracks. Similarity is
                the cosine of the angle between the two vectors. Artists and tracks are matched after lowercasing and
                collapsing spaces.
              </InfoTip>
            }
          >
            <div className="space-y-4">
              <Meter label="Artists" value={result.similarity.artist} />
              <Meter label="Tracks" value={result.similarity.track} />
              <Meter label="Genres" value={result.similarity.genre} note={noGenre ? 'n/a (no genre data)' : undefined} />
            </div>
            {noGenre && <p className="mt-3 text-xs text-gray-500">At least one profile has no plays with a genre, so genre similarity cannot be measured.</p>}
          </Card>
          <Card title="Music DNA overlay">
            <DnaRadar
              series={[
                { name: displayName(result.left), dna: result.left.music_dna, color: '#6366f1' },
                { name: displayName(result.right), dna: result.right.music_dna, color: '#f59e0b' },
              ]}
            />
            <p className="text-xs text-gray-500">Dimensions without enough data are plotted at 0.</p>
          </Card>
          <Card title="Side by side" className="lg:col-span-2">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-gray-500">
                    <th className="py-1 pr-4 font-medium" />
                    <th className="py-1 pr-4 font-medium">{displayName(result.left)}</th>
                    <th className="py-1 font-medium">{displayName(result.right)}</th>
                  </tr>
                </thead>
                <tbody className="[&_td]:py-1.5 [&_td]:pr-4 [&_tr]:border-t [&_tr]:border-gray-200 dark:[&_tr]:border-gray-800">
                  <tr><td>Plays</td><td>{formatNumber(result.left.plays_used)}</td><td>{formatNumber(result.right.plays_used)}</td></tr>
                  <tr><td>Artists</td><td>{formatNumber(result.left.listening_stats.unique_artists)}</td><td>{formatNumber(result.right.listening_stats.unique_artists)}</td></tr>
                  <tr><td>Window (UTC)</td><td>{formatWindow(result.left.window_start, result.left.window_end)}</td><td>{formatWindow(result.right.window_start, result.right.window_end)}</td></tr>
                  {DIMENSIONS.map((d) => (
                    <tr key={d.key}>
                      <td>{d.label}</td>
                      <td>{result.left.music_dna.dimensions[d.key].score?.toFixed(1) ?? 'Not enough data'}</td>
                      <td>{result.right.music_dna.dimensions[d.key].score?.toFixed(1) ?? 'Not enough data'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </div>
  )
}
