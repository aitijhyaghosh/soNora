'use client'

import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import AuditBanner from '@/components/AuditBanner'
import { DurationSummary, TemporalCharts, TopLists } from '@/components/Charts'
import CompareView from '@/components/CompareView'
import DnaPanel from '@/components/DnaPanel'
import RecapView from '@/components/RecapView'
import RecommendationsPanel from '@/components/RecommendationsPanel'
import UploadPanel from '@/components/UploadPanel'
import { EmptyState, ErrorBanner, Skeleton, Stat } from '@/components/ui'
import { ApiError, deleteAnalysis, getAnalysis } from '@/lib/api'
import { displayName, formatNumber, formatWindow } from '@/lib/format'
import type { AnalysisSummary, IngestAudit, ImportResponse } from '@/lib/types'

type Tab = 'upload' | 'overview' | 'dna' | 'compare' | 'recap' | 'recommendations'
const TABS: { key: Tab; label: string }[] = [
  { key: 'upload', label: 'Upload' },
  { key: 'overview', label: 'Overview' },
  { key: 'dna', label: 'Music DNA' },
  { key: 'compare', label: 'Compare' },
  { key: 'recap', label: 'Recap' },
  { key: 'recommendations', label: 'Recommendations' },
]
const STORAGE_KEY = 'sonora.profiles'

interface StoredProfile {
  id: string
  name: string | null
}

function OverviewSkeleton() {
  return (
    <div className="space-y-6" aria-busy aria-label="Loading analysis">
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-20" />
        ))}
      </div>
      <Skeleton className="h-80" />
      <Skeleton className="h-56" />
    </div>
  )
}

export default function Dashboard() {
  const [tab, setTab] = useState<Tab>('overview')
  const [profiles, setProfiles] = useState<StoredProfile[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [cache, setCache] = useState<Record<string, AnalysisSummary>>({})
  // The audit is only returned by the import call, so it lives in memory for this visit.
  const [audits, setAudits] = useState<Record<string, IngestAudit>>({})
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [ready, setReady] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => {
    try {
      const stored: StoredProfile[] = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]')
      setProfiles(stored)
      if (stored[0]) {
        setSelected(stored[0].id)
        // Keep the calm upload-first landing flow on every fresh load.
      }
    } catch {
      // Ignore unreadable storage and start empty.
    }
    setReady(true)
  }, [])

  useEffect(() => {
    if (ready) localStorage.setItem(STORAGE_KEY, JSON.stringify(profiles))
  }, [profiles, ready])

  const dropProfile = useCallback((id: string, message: string) => {
    setProfiles((p) => p.filter((x) => x.id !== id))
    setSelected((s) => (s === id ? null : s))
    setError(`${message} It was removed from your list.`)
  }, [])

  const removeSelected = useCallback(async () => {
    if (!selected) return
    const current = profiles.find((profile) => profile.id === selected)
    const label = current ? displayName(current) : 'this analysis'
    if (!window.confirm(`Delete ${label}? This permanently removes the stored analysis and its listening records.`)) return
    try {
      await deleteAnalysis(selected)
      const remaining = profiles.filter((profile) => profile.id !== selected)
      setProfiles(remaining)
      setCache((items) => { const next = { ...items }; delete next[selected]; return next })
      setAudits((items) => { const next = { ...items }; delete next[selected]; return next })
      setSelected(remaining[0]?.id ?? null)
      setTab('overview')
      setError(null)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not delete the analysis.')
    }
  }, [profiles, selected])

  const loadSelected = useCallback(async () => {
    if (!selected || cache[selected]) return
    setLoading(true)
    setError(null)
    try {
      const analysis = await getAnalysis(selected)
      setCache((c) => ({ ...c, [selected]: analysis }))
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) dropProfile(selected, e.message + '.')
      else setError(e instanceof ApiError ? e.message : 'Could not load the analysis.')
    } finally {
      setLoading(false)
    }
  }, [selected, cache, dropProfile])

  useEffect(() => {
    void loadSelected()
    // Only reload when the selection changes, not on every cache write.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected])

  function handleImported(r: ImportResponse) {
    const a = r.analysis
    setCache((c) => ({ ...c, [a.id]: a }))
    setAudits((x) => ({ ...x, [a.id]: r.ingest_result.audit }))
    setProfiles((p) => [{ id: a.id, name: a.name }, ...p.filter((x) => x.id !== a.id)])
    setSelected(a.id)
    setError(null)
    setTab('overview')
  }

  const analysis = selected ? cache[selected] : undefined
  const needsAnalysis = tab === 'overview' || tab === 'dna' || tab === 'recommendations'
  const noProfile = ready && !selected && !loading

  return (
    <div className="min-h-screen bg-canvas">
      <header className="border-b border-blush-border bg-white/90 print:hidden">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-5 lg:px-8">
          <Link href="/" className="text-xl font-semibold tracking-[-0.04em] text-plum">So<span className="text-accent">Nora</span></Link>
          <button onClick={() => setMenuOpen(true)} className="sonora-focus flex items-center gap-2 rounded-xl border border-blush-border bg-blush-soft px-4 py-2 text-sm font-medium text-plum transition hover:bg-blush">
            <span className="text-accent">☰</span> Menu
          </button>
        </div>
        <div className="mx-auto max-w-6xl px-5 pb-4 text-xs text-muted-dim lg:px-8">
          {analysis ? 'Your listening story, in one calm place.' : 'Turn your listening history into something you can feel.'}
        </div>
      </header>
      {menuOpen && (
        <>
          <button aria-label="Close menu" className="fixed inset-0 z-40 bg-plum/20 backdrop-blur-[2px] print:hidden" onClick={() => setMenuOpen(false)} />
          <aside className="fixed right-0 top-0 z-50 flex h-full w-full max-w-sm flex-col border-l border-blush-border bg-white p-6 shadow-2xl print:hidden">
            <div className="flex items-center justify-between">
              <p className="text-lg font-semibold text-plum">SoNora menu</p>
              <button onClick={() => setMenuOpen(false)} aria-label="Close menu" className="sonora-focus rounded-lg p-2 text-xl text-muted hover:bg-blush-soft">×</button>
            </div>
            {profiles.length > 0 && <div className="mt-8"><label className="block text-sm font-medium text-plum"><span className="mb-2 block text-xs uppercase tracking-[.12em] text-muted">Profile</span><select value={selected ?? ''} onChange={(e) => setSelected(e.target.value)} className="sonora-focus w-full rounded-xl border border-blush-border bg-blush-soft px-3 py-2.5 text-plum outline-none">{profiles.map((p) => <option key={p.id} value={p.id}>{displayName(p)}</option>)}</select></label><button onClick={() => { setMenuOpen(false); void removeSelected() }} className="sonora-focus mt-3 text-xs font-medium text-muted transition hover:text-accent">Delete current profile</button></div>}
            <nav aria-label="Sections" className="mt-8 space-y-1">
              {TABS.map((item) => <button key={item.key} onClick={() => { setTab(item.key); setMenuOpen(false) }} aria-current={tab === item.key ? 'page' : undefined} className={`sonora-focus flex w-full items-center justify-between rounded-xl px-4 py-3 text-left text-sm font-medium transition ${tab === item.key ? 'bg-blush text-accent' : 'text-muted hover:bg-blush-soft hover:text-plum'}`}><span>{item.label}</span>{tab === item.key && <span>›</span>}</button>)}
            </nav>
          </aside>
        </>
      )}

      <main className="mx-auto max-w-6xl space-y-8 px-5 py-8 lg:px-8 print:max-w-none print:p-0">
        {error && (
          <ErrorBanner
            message={error}
            onDismiss={() => setError(null)}
            onRetry={selected && !cache[selected] ? () => void loadSelected() : undefined}
          />
        )}

        {tab === 'upload' && <>
          <div className="animate-fade-up max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-[.16em] text-accent">Welcome to SoNora</p>
            <h1 className="mt-3 text-3xl font-semibold tracking-[-.04em] text-plum sm:text-4xl">A gentler way to hear your listening habits.</h1>
            <p className="mt-3 max-w-xl text-sm leading-6 text-muted">Bring a CSV or JSON export. We’ll turn it into a clear, personal view of your patterns, favorites and musical DNA.</p>
          </div>
          <UploadPanel onImported={handleImported} />
        </>}

        {needsAnalysis && noProfile && (
          <EmptyState
            title="No listening history yet"
            action={
              <button onClick={() => setTab('upload')} className="sonora-focus rounded-xl bg-accent px-5 py-2.5 text-sm font-medium text-white shadow-lg shadow-pink-200 transition hover:bg-accent-strong">
                Upload a file
              </button>
            }
          >
            Import a Spotify or Last.fm export to see your top artists, listening patterns and Music DNA.
          </EmptyState>
        )}

        {needsAnalysis && selected && !analysis && !error && <OverviewSkeleton />}

        {tab === 'overview' && analysis && (
          <>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-[.16em] text-accent">Listening overview</p>
                <h1 className="text-3xl font-semibold tracking-tight text-plum">{displayName(analysis)}</h1>
                <p className="text-sm text-muted">{formatWindow(analysis.window_start, analysis.window_end)} (UTC)</p>
              </div>
              <div className="flex gap-2 print:hidden">
                <button onClick={() => setTab('upload')} className="sonora-focus rounded-xl bg-accent px-3.5 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-accent-strong">Upload</button>
                <button onClick={() => void removeSelected()} className="sonora-focus rounded-xl border border-blush-border bg-white px-3.5 py-2 text-sm font-medium text-muted transition hover:border-pink-300 hover:bg-blush-soft hover:text-accent">Delete</button>
              </div>
            </div>
            {audits[analysis.id] && <AuditBanner audit={audits[analysis.id]} />}
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              <Stat label="Plays" value={formatNumber(analysis.listening_stats.total_plays)} />
              <Stat label="Artists" value={formatNumber(analysis.listening_stats.unique_artists)} />
              <Stat label="Tracks" value={formatNumber(analysis.listening_stats.unique_tracks)} />
              <Stat
                label="Genre coverage"
                value={
                  analysis.diversity_report.unknown_genre_share === null
                    ? 'n/a'
                    : `${Math.round((1 - analysis.diversity_report.unknown_genre_share) * 100)}%`
                }
                hint="plays with a genre"
              />
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <TopLists stats={analysis.listening_stats} />
              <DurationSummary stats={analysis.listening_stats} />
            </div>
            <TemporalCharts stats={analysis.listening_stats} />
          </>
        )}

        {tab === 'dna' && analysis && <DnaPanel dna={analysis.music_dna} name={displayName(analysis)} />}

        {tab === 'recommendations' && selected && (
          <RecommendationsPanel id={selected} onMissing={(m) => dropProfile(selected, m + '.')} />
        )}

        {tab === 'compare' &&
          (ready ? (
            <CompareView
              profiles={profiles}
              initialLeft={selected}
              onGoUpload={() => setTab('upload')}
              onMissing={(m) => setError(m)}
            />
          ) : (
            <Skeleton className="h-40" />
          ))}

        {tab === 'recap' &&
          (selected ? (
            <RecapView id={selected} onMissing={(m) => dropProfile(selected, m + '.')} />
          ) : (
            ready && (
              <EmptyState title="No recap yet">Import a listening history to build a shareable recap card.</EmptyState>
            )
          ))}
      </main>
    </div>
  )
}
