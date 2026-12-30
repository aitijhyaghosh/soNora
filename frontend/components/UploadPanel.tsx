'use client'

import { useEffect, useRef, useState } from 'react'
import { ApiError, MAX_UPLOAD_BYTES, importAnalysis } from '@/lib/api'
import type { ImportResponse } from '@/lib/types'
import { Card, ErrorBanner } from './ui'

const FIELDS: { field: string; required: boolean; accepted: string }[] = [
  { field: 'track_title', required: true, accepted: 'track_title, track, trackname, master_metadata_track_name' },
  { field: 'artist_name', required: true, accepted: 'artist_name, artist, artistname, master_metadata_album_artist_name' },
  { field: 'timestamp', required: true, accepted: 'timestamp, ts, endtime, date, uts, played_at (ISO 8601, epoch seconds or ms)' },
  { field: 'source_platform', required: false, accepted: 'source_platform, platform. Required per row unless you set a default below' },
  { field: 'duration_ms', required: false, accepted: 'duration_ms, ms_played, msplayed' },
  { field: 'genre', required: false, accepted: 'genre' },
  { field: 'album_or_track_id', required: false, accepted: 'album_or_track_id, spotify_track_uri, track_id' },
]

function formatOf(file: File): 'csv' | 'json' | null {
  const extension = file.name.split('.').pop()?.toLowerCase()
  return extension === 'csv' || extension === 'json' ? extension : null
}

export default function UploadPanel({ onImported }: { onImported: (r: ImportResponse) => void }) {
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [platform, setPlatform] = useState('')
  const [guideOpen, setGuideOpen] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const dragDepth = useRef(0)

  useEffect(() => {
    const preventWindowFileNavigation = (event: DragEvent) => {
      event.preventDefault()
      event.stopPropagation()
    }
    window.addEventListener('dragover', preventWindowFileNavigation)
    window.addEventListener('drop', preventWindowFileNavigation)
    return () => {
      window.removeEventListener('dragover', preventWindowFileNavigation)
      window.removeEventListener('drop', preventWindowFileNavigation)
    }
  }, [])

  async function handleFile(file: File | undefined) {
    if (!file || busy) return
    setError(null)
    const format = formatOf(file)
    if (!format) {
      setError(`"${file.name}" is not supported. Upload a .csv or .json file.`)
      return
    }
    if (file.size === 0) {
      setError(`"${file.name}" is empty.`)
      return
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setError(`"${file.name}" is ${(file.size / 1024 / 1024).toFixed(1)} MB. The limit is ${MAX_UPLOAD_BYTES / 1024 / 1024} MB.`)
      return
    }
    setBusy(true)
    try {
      const response = await importAnalysis({
        file_content: await file.text(),
        file_format: format,
        name: name.trim() || file.name.replace(/\.[^.]+$/, ''),
        source_platform: platform.trim() || undefined,
      })
      setName('')
      onImported(response)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not read the file.')
    } finally {
      setBusy(false)
      if (input.current) input.current.value = ''
    }
  }

  return (
    <div className="space-y-4">
      {error && <ErrorBanner title="Upload failed" message={error} onDismiss={() => setError(null)} />}
      <div
        onDragEnter={(e) => { e.preventDefault(); e.stopPropagation(); dragDepth.current += 1; setDragging(true) }}
        onDragOver={(e) => { e.preventDefault(); e.stopPropagation(); e.dataTransfer.dropEffect = 'copy'; setDragging(true) }}
        onDragLeave={(e) => { e.preventDefault(); e.stopPropagation(); dragDepth.current = Math.max(0, dragDepth.current - 1); if (dragDepth.current === 0) setDragging(false) }}
        onDrop={(e) => { e.preventDefault(); e.stopPropagation(); dragDepth.current = 0; setDragging(false); void handleFile(e.dataTransfer.files[0]) }}
        className={`sonora-card flex min-h-[285px] flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-12 text-center transition-all duration-300 ${dragging ? 'border-accent bg-blush-soft shadow-glow' : 'border-blush-border hover:border-pink-300'}`}
      >
        {busy ? (
          <div role="status" className="space-y-3"><div className="mx-auto h-8 w-8 animate-spin rounded-full border-4 border-pink-100 border-t-accent" /><p className="text-sm text-muted">Analyzing your listening history…</p></div>
        ) : (
          <>
            <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-blush text-2xl text-accent">↑</div>
            <p className="text-xl font-semibold tracking-tight text-plum">Drop your listening history here</p>
            <p className="mt-2 text-sm text-muted">CSV or JSON · up to {MAX_UPLOAD_BYTES / 1024 / 1024} MB</p>
            <button onClick={() => input.current?.click()} className="sonora-focus mt-6 rounded-xl bg-accent px-5 py-2.5 text-sm font-medium text-white shadow-lg shadow-pink-200 transition hover:bg-accent-strong">Choose file</button>
          </>
        )}
        <input ref={input} type="file" accept=".csv,.json" className="hidden" aria-label="Listening history file" onChange={(e) => void handleFile(e.target.files?.[0])} />
      </div>
      <div className="sonora-card rounded-2xl border p-5">
        <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
          <label className="text-sm"><span className="mb-1.5 block font-medium text-plum">Profile name <span className="font-normal text-muted-dim">(optional)</span></span><input value={name} onChange={(e) => setName(e.target.value)} maxLength={255} placeholder="e.g. My 2024 listening" className="sonora-focus w-full rounded-xl border border-blush-border bg-blush-soft px-3 py-2.5 text-plum placeholder:text-muted-dim outline-none" /></label>
          <label className="text-sm"><span className="mb-1.5 block font-medium text-plum">Default platform <span className="font-normal text-muted-dim">(optional)</span></span><input value={platform} onChange={(e) => setPlatform(e.target.value)} placeholder="e.g. Last.fm" className="sonora-focus w-full rounded-xl border border-blush-border bg-blush-soft px-3 py-2.5 text-plum placeholder:text-muted-dim outline-none" /></label>
          <p className="pb-2 text-xs text-muted">Fills rows without a platform.</p>
        </div>
      </div>
      <div className="text-center"><button type="button" onClick={() => setGuideOpen((open) => !open)} aria-expanded={guideOpen} className="sonora-focus rounded-lg px-3 py-2 text-sm font-medium text-accent transition hover:bg-blush-soft">{guideOpen ? 'Hide' : 'Show'} format guide <span aria-hidden>{guideOpen ? '⌃' : '⌄'}</span></button></div>
      {guideOpen && <Card title="Format guide" subtitle="Column names are case-insensitive. Invalid rows are reported after import." className="animate-fade-up">
        <div className="overflow-hidden rounded-xl border border-blush-border"><div className="grid grid-cols-[minmax(120px,.7fr)_1fr] bg-blush-soft px-3 py-2 text-[10px] font-semibold uppercase tracking-[.12em] text-muted"><span>Field</span><span>Accepted names</span></div><dl className="divide-y divide-pink-100">{FIELDS.map((f) => <div key={f.field} className="grid grid-cols-[minmax(120px,.7fr)_1fr] gap-3 px-3 py-2.5 text-xs"><dt className="font-mono font-semibold text-plum">{f.field}<span className={`ml-2 rounded px-1.5 py-0.5 font-sans text-[9px] ${f.required ? 'bg-blush text-accent' : 'bg-pink-50 text-muted'}`}>{f.required ? 'required' : 'optional'}</span></dt><dd className="text-muted">{f.accepted}</dd></div>)}</dl></div>
        <pre className="mt-4 overflow-x-auto rounded-xl bg-plum p-3 text-xs text-pink-100">{`track_title,artist_name,timestamp,source_platform,genre\nBohemian Rhapsody,Queen,2024-01-15T14:30:00Z,Spotify,Rock`}</pre>
        <p className="mt-3 text-xs text-muted">JSON can be a list of rows or an object with a <code>records</code> list. Music DNA needs at least 20 plays.</p>
      </Card>}
    </div>
  )
}
