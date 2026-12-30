'use client'

import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Legend, Tooltip } from 'recharts'
import type { DimensionName, DimensionScore, MusicDNA } from '@/lib/types'
import { formatPercent } from '@/lib/format'
import { AXIS_TICK, Card, InfoTip, chartTooltipStyle } from './ui'

export const DIMENSIONS: { key: DimensionName; label: string; blurb: string }[] = [
  { key: 'discovery', label: 'Discovery', blurb: 'How much of your listening is new tracks and newly heard artists.' },
  { key: 'loyalty', label: 'Loyalty', blurb: 'How concentrated your plays are on a few artists and tracks.' },
  { key: 'diversity', label: 'Diversity', blurb: 'How evenly plays are spread across artists and genres.' },
  { key: 'consistency', label: 'Consistency', blurb: 'How regularly you listen, by day, hour and weekday.' },
  { key: 'exploration', label: 'Exploration', blurb: 'How many different artists and genres you reach per week.' },
]

function Breakdown({ dim }: { dim: DimensionScore }) {
  if (dim.status !== 'ok') {
    return <p>{dim.reason}</p>
  }
  return (
    <div className="space-y-2">
      <p className="font-mono text-[11px] leading-snug">{dim.formula}</p>
      <ul className="space-y-1.5">
        {dim.features.map((f) => (
          <li key={f.name}>
            <div className="flex justify-between gap-2">
              <span className="font-semibold">{f.name}</span>
              <span className="tabular-nums">
                {f.available ? `${formatPercent(f.applied_weight)} × ${f.normalized_value?.toFixed(2)} = ${f.contribution.toFixed(1)}` : 'not used'}
              </span>
            </div>
            <p className="text-muted">{f.available ? f.description : f.unavailable_reason}</p>
          </li>
        ))}
      </ul>
    </div>
  )
}

function DimensionCard({ meta, dim }: { meta: (typeof DIMENSIONS)[number]; dim: DimensionScore }) {
  const ok = dim.status === 'ok' && dim.score !== null
  return (
    <div
      className={`rounded-xl border p-4 ${
        ok
          ? 'sonora-card bg-surface border-white/10'
          : 'border border-dashed border-white/10 bg-white/[0.025]'
      }`}
    >
      <div className="flex items-center justify-between">
        <h3 className="font-semibold">{meta.label}</h3>
        <InfoTip label={`How ${meta.label} is calculated`}>
          <p className="mb-2 font-semibold">{meta.label}: {meta.blurb}</p>
          <Breakdown dim={dim} />
        </InfoTip>
      </div>
      {ok ? (
        <>
          <p className="mt-2 text-4xl font-bold tabular-nums">
            {dim.score!.toFixed(1)}
            <span className="ml-1 text-sm font-normal text-gray-500">/ 100</span>
          </p>
          <div className="mt-3 h-2 overflow-hidden rounded-full bg-pink-100" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={dim.score!} aria-label={`${meta.label} score`}>
            <div className="h-full rounded-full bg-accent" style={{ width: `${dim.score}%` }} />
          </div>
          <p className="mt-2 text-xs text-muted">{meta.blurb}</p>
        </>
      ) : (
        <>
          <p className="mt-2 text-lg font-semibold text-zinc-200">Not enough data</p>
          <p className="mt-1 text-sm text-muted">{dim.reason}</p>
        </>
      )}
    </div>
  )
}

export function DnaRadar({
  series,
}: {
  series: { name: string; dna: MusicDNA; color: string }[]
}) {
  const data = DIMENSIONS.map((d) => {
    const row: Record<string, string | number> = { dimension: d.label }
    series.forEach((s, i) => {
      row[`s${i}`] = s.dna.dimensions[d.key].score ?? 0
    })
    return row
  })
  return (
    <div className="h-80">
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart data={data} outerRadius="75%">
          <PolarGrid strokeOpacity={0.4} />
          <PolarAngleAxis dataKey="dimension" tick={{ ...AXIS_TICK, fontSize: 12 }} />
          <PolarRadiusAxis domain={[0, 100]} tick={AXIS_TICK} angle={90} />
          {series.map((s, i) => (
            <Radar key={s.name} name={s.name} dataKey={`s${i}`} stroke={s.color} fill={s.color} fillOpacity={0.25} />
          ))}
          <Tooltip {...chartTooltipStyle} />
          {series.length > 1 && <Legend />}
        </RadarChart>
      </ResponsiveContainer>
    </div>
  )
}

export default function DnaPanel({ dna, name }: { dna: MusicDNA; name: string }) {
  const scored = DIMENSIONS.filter((d) => dna.dimensions[d.key].status === 'ok').length
  const missing = DIMENSIONS.length - scored
  return (
    <div className="space-y-6">
      {scored === 0 && (
        <div role="status" className="rounded-lg border border-blush-border bg-accent-soft p-4 text-sm text-zinc-300">
          <p className="font-semibold">Music DNA needs more history</p>
          <p>
            None of the five dimensions has enough data yet ({dna.plays_used} plays used). Each dimension lists what it still needs below.
          </p>
        </div>
      )}
      <div className="grid gap-6 lg:grid-cols-5">
        {scored > 0 && (
          <Card
            className="lg:col-span-2"
            title="Music DNA"
            subtitle={missing > 0 ? `${missing} dimension${missing > 1 ? 's' : ''} without enough data plotted at 0` : 'Scores from 0 to 100'}
          >
            <DnaRadar series={[{ name, dna, color: '#6366f1' }]} />
          </Card>
        )}
        <div className={`grid gap-4 sm:grid-cols-2 ${scored > 0 ? 'lg:col-span-3' : 'lg:col-span-5 lg:grid-cols-3'}`}>
          {DIMENSIONS.map((d) => (
            <DimensionCard key={d.key} meta={d} dim={dna.dimensions[d.key]} />
          ))}
        </div>
      </div>
      <p className="text-xs text-muted-dim">
        Scores describe patterns in this file only. They are not a judgement of taste. Hover or focus the (i) buttons for each formula.
      </p>
    </div>
  )
}
