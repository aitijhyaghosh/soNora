'use client'

import { useCallback, useEffect, useState } from 'react'
import { ApiError, exportAnalysis } from '@/lib/api'
import type { ExportResponse } from '@/lib/types'
import { displayName, formatDate, formatDuration, formatNumber, formatWindow, hourLabel } from '@/lib/format'
import { DIMENSIONS } from './DnaPanel'
import { ErrorBanner, Skeleton } from './ui'

export default function RecapView({ id, onMissing }: { id: string; onMissing: (message: string) => void }) {
  const [data, setData] = useState<ExportResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setData(null)
    setError(null)
    try {
      setData(await exportAnalysis(id))
    } catch (e) {
      const message = e instanceof ApiError ? e.message : 'Could not load the recap.'
      setError(message)
      if (e instanceof ApiError && e.status === 404) onMissing(message)
    }
  }, [id, onMissing])

  useEffect(() => {
    void load()
  }, [load])

  if (error) return <ErrorBanner title="Recap unavailable" message={error} onRetry={() => void load()} />
  if (!data) {
    return (
      <div className="mx-auto max-w-2xl space-y-4" aria-busy>
        <Skeleton className="h-10 w-1/2" />
        <Skeleton className="h-96" />
      </div>
    )
  }

  const { analysis, listening_stats: stats, music_dna: dna } = data
  const peakHour = Object.entries(stats.plays_by_hour).reduce((a, b) => (b[1] > a[1] ? b : a), ['0', 0])
  const filename = `sonora-recap-${analysis.id.slice(0, 8)}`

  function download() {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${filename}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-4">
      <div className="mx-auto flex max-w-2xl flex-wrap justify-end gap-2 print:hidden">
        <button onClick={() => window.print()} className="rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white shadow-lg shadow-accent/10 transition hover:bg-accent-strong">
          Print or save as PDF
        </button>
        <button onClick={download} className="rounded-lg border border-white/10 bg-white px-4 py-2.5 text-sm font-medium text-zinc-300 hover:bg-white/[0.06]">
          Download data (JSON)
        </button>
      </div>

      {/* The card keeps a light theme so screen and print match. */}
      <article
        aria-label="Listening recap"
        className="mx-auto max-w-2xl rounded-[1.5rem] bg-white p-9 text-gray-900 shadow-2xl shadow-black/30 ring-1 ring-white/10 print:shadow-none print:ring-0"
        style={{ breakInside: 'avoid', printColorAdjust: 'exact', WebkitPrintColorAdjust: 'exact' }}
      >
        <header className="border-b border-gray-200 pb-4">
          <p className="text-xs font-semibold uppercase tracking-widest text-indigo-600">SoNora recap</p>
          <h2 className="mt-1 text-3xl font-bold">{displayName(analysis)}</h2>
          <p className="text-sm text-gray-500">{formatWindow(analysis.window_start, analysis.window_end)} (UTC)</p>
        </header>

        <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-4">
          {[
            ['Plays', formatNumber(stats.total_plays)],
            ['Artists', formatNumber(stats.unique_artists)],
            ['Listening', formatDuration(stats.total_listening_ms)],
            ['Peak hour', `${hourLabel(Number(peakHour[0]))} UTC`],
          ].map(([label, value]) => (
            <div key={label}>
              <p className="text-2xl font-bold tabular-nums">{value}</p>
              <p className="text-xs uppercase tracking-wide text-gray-500">{label}</p>
            </div>
          ))}
        </div>

        <div className="mt-6 grid gap-6 sm:grid-cols-2">
          <div>
            <h3 className="text-sm font-semibold uppercase tracking-wide text-gray-500">Top artists</h3>
            <ol className="mt-2 space-y-1">
              {stats.top_artists.slice(0, 5).map((a, i) => (
                <li key={a.artist_name} className="flex justify-between gap-2 text-sm">
                  <span className="truncate">{i + 1}. {a.artist_name}</span>
                  <span className="tabular-nums text-gray-500">{a.plays}</span>
                </li>
              ))}
            </ol>
          </div>
          <div>
            <h3 className="text-sm font-semibold uppercase tracking-wide text-gray-500">Top tracks</h3>
            <ol className="mt-2 space-y-1">
              {stats.top_tracks.slice(0, 5).map((t, i) => (
                <li key={`${t.artist_name}-${t.track_title}`} className="flex justify-between gap-2 text-sm">
                  <span className="truncate">{i + 1}. {t.track_title}</span>
                  <span className="tabular-nums text-gray-500">{t.plays}</span>
                </li>
              ))}
            </ol>
          </div>
        </div>

        <div className="mt-6">
          <h3 className="text-sm font-semibold uppercase tracking-wide text-gray-500">Music DNA</h3>
          <ul className="mt-2 space-y-2">
            {DIMENSIONS.map((d) => {
              const dim = dna.dimensions[d.key]
              return (
                <li key={d.key} className="text-sm">
                  <div className="flex justify-between">
                    <span>{d.label}</span>
                    <span className="tabular-nums font-semibold">{dim.score === null ? 'Not enough data' : dim.score.toFixed(1)}</span>
                  </div>
                  <div className="mt-1 h-2 rounded-full bg-gray-200">
                    <div className="h-2 rounded-full bg-accent" style={{ width: `${dim.score ?? 0}%` }} />
                  </div>
                </li>
              )
            })}
          </ul>
        </div>

        <footer className="mt-6 flex justify-between border-t border-gray-200 pt-3 text-xs text-gray-500">
          <span>Longest streak: {stats.longest_streak?.length ?? 0} days</span>
          <span>Generated {formatDate(data.exported_at)}</span>
        </footer>
      </article>
    </div>
  )
}
