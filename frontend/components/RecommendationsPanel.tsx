'use client'
import { useCallback, useEffect, useState } from 'react'
import { ApiError, getRecommendations } from '@/lib/api'
import type { Recommendation, RecommendationsResponse } from '@/lib/types'
import { Card, EmptyState, ErrorBanner, InfoTip, Skeleton } from './ui'
function RecommendationCard({ item }: { item: Recommendation }) {
  return <article className="rounded-lg border border-white/[0.08] bg-white/[0.02] p-4 transition hover:border-white/15 hover:bg-white/[0.04]"><div className="flex items-start justify-between gap-3"><div><h3 className="font-semibold">{item.title}</h3><p className="mt-1 text-xs font-medium uppercase tracking-wide text-accent">{item.novelty_label}</p></div><InfoTip label={`Evidence for ${item.title}`}><ul className="list-disc space-y-1 pl-4">{item.evidence.map((e) => <li key={e}>{e}</li>)}</ul></InfoTip></div><p className="mt-3 text-sm text-muted">{item.reason}</p></article>
}
function Group({ title, description, items, distinct }: { title: string; description: string; items: Recommendation[]; distinct?: boolean }) {
  return <Card title={title} subtitle={description} className={distinct ? 'border-accent/20 bg-accent-soft' : ''}>{items.length ? <div className="grid gap-3 md:grid-cols-2">{items.map((item) => <RecommendationCard key={item.id} item={item} />)}</div> : <EmptyState title="No recommendations yet">Keep listening or add genre metadata to unlock this section.</EmptyState>}</Card>
}
export default function RecommendationsPanel({ id, onMissing }: { id: string; onMissing: (message: string) => void }) {
  const [data, setData] = useState<RecommendationsResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(async () => { setData(null); setError(null); try { setData(await getRecommendations(id)) } catch (e) { const message = e instanceof ApiError ? e.message : 'Could not load recommendations.'; setError(message); if (e instanceof ApiError && e.status === 404) onMissing(message) } }, [id, onMissing])
  useEffect(() => { void load() }, [load])
  if (error) return <ErrorBanner title="Recommendations unavailable" message={error} onRetry={() => void load()} />
  if (!data) return <div className="space-y-6" aria-busy><Skeleton className="h-64" /><Skeleton className="h-64" /></div>
  return <div className="space-y-6"><div><h1 className="text-2xl font-bold">Recommendations</h1><p className="text-sm text-muted">Deterministic suggestions grounded in this stored analysis.</p></div><Group title="For Your History & Analytics" description="Suggestions based on your artists, tracks, listening rhythm, streaks and Music DNA." items={data.history_analytics} /><Group title="New Genre Trend Picks" description="Curated genre experiments prioritized by what is absent or lightly represented in your history." items={data.new_genre_trends} distinct /></div>
}
