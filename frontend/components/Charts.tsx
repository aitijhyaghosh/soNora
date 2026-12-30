'use client'

import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { ListeningStats } from '@/lib/types'
import { formatDate, formatDuration, formatNumber, formatTrackLength, hourLabel, truncate } from '@/lib/format'
import { AXIS_TICK, Card, EmptyState, Stat, chartTooltipStyle } from './ui'

const INDIGO = '#8b7cf6'
const INDIGO_DARK = '#b0a6ff'

export function TopLists({ stats }: { stats: ListeningStats }) {
  const [mode, setMode] = useState<'artists' | 'tracks'>('artists')
  const data =
    mode === 'artists'
      ? stats.top_artists.map((a) => ({ label: a.artist_name, plays: a.plays }))
      : stats.top_tracks.map((t) => ({ label: `${t.track_title} · ${t.artist_name}`, plays: t.plays }))

  return (
    <Card
      title="Top plays"
      subtitle="Ten most played, by play count"
      action={
        <div role="tablist" aria-label="Top list" className="flex rounded-lg border border-white/10 bg-white/[0.03] p-0.5 text-sm">
          {(['artists', 'tracks'] as const).map((m) => (
            <button
              key={m}
              role="tab"
              aria-selected={mode === m}
              onClick={() => setMode(m)}
              className={`rounded-md px-3 py-1 capitalize ${mode === m ? 'bg-accent text-white shadow-sm' : 'text-muted hover:text-zinc-200'}`}
            >
              {m}
            </button>
          ))}
        </div>
      }
    >
      {data.length === 0 ? (
        <EmptyState title="No plays to rank" />
      ) : (
        <div style={{ height: Math.max(220, data.length * 34 + 30) }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16 }}>
              <CartesianGrid horizontal={false} stroke="#ffffff" strokeDasharray="3 5" strokeOpacity={0.08} />
              <XAxis type="number" allowDecimals={false} tick={AXIS_TICK} />
              <YAxis type="category" dataKey="label" width={170} tick={AXIS_TICK} tickFormatter={(v: string) => truncate(v, 26)} interval={0} />
              <Tooltip {...chartTooltipStyle} cursor={{ fill: 'rgba(99,102,241,0.1)' }} formatter={(v: number) => [formatNumber(v), 'Plays']} />
              <Bar dataKey="plays" fill={INDIGO} radius={[0, 6, 6, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  )
}

export function DurationSummary({ stats }: { stats: ListeningStats }) {
  const donut = [
    { name: 'With duration', value: stats.plays_with_duration },
    { name: 'Missing duration', value: stats.plays_missing_duration },
  ]
  return (
    <Card title="Listening duration" subtitle="Plays with no recorded duration are left out of totals, not counted as zero">
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="grid grid-cols-2 gap-3">
          <Stat label="Total time" value={formatDuration(stats.total_listening_ms)} />
          <Stat label="Avg track" value={formatTrackLength(stats.average_duration_ms)} hint="min:sec" />
          <Stat label="Longest streak" value={`${stats.longest_streak?.length ?? 0} d`} hint={stats.longest_streak?.start ? `from ${formatDate(stats.longest_streak.start)}` : undefined} />
          <Stat label="Current streak" value={`${stats.current_streak.length} d`} hint="ending at last play" />
        </div>
        <div className="flex flex-col items-center justify-center">
          {stats.total_plays === 0 ? (
            <p className="text-sm text-gray-500">No plays</p>
          ) : (
            <>
              <div className="h-36 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={donut} dataKey="value" innerRadius={38} outerRadius={60} paddingAngle={2} stroke="none">
                      <Cell fill={INDIGO} />
                      <Cell fill="#d1d5db" />
                    </Pie>
                    <Tooltip {...chartTooltipStyle} formatter={(v: number, n: string) => [formatNumber(v), n]} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <p className="text-xs text-muted">
                {formatNumber(stats.plays_with_duration)} with duration · {formatNumber(stats.plays_missing_duration)} missing
              </p>
            </>
          )}
        </div>
      </div>
    </Card>
  )
}

function PeakBars({
  data,
  highlight = true,
  height = 220,
}: {
  data: { label: string; plays: number }[]
  highlight?: boolean
  height?: number
}) {
  const peak = Math.max(...data.map((d) => d.plays))
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ left: -16, right: 8 }}>
          <CartesianGrid vertical={false} stroke="#ffffff" strokeDasharray="3 5" strokeOpacity={0.08} />
          <XAxis dataKey="label" tick={AXIS_TICK} interval="preserveStartEnd" />
          <YAxis allowDecimals={false} tick={AXIS_TICK} />
          <Tooltip {...chartTooltipStyle} cursor={{ fill: 'rgba(99,102,241,0.1)' }} formatter={(v: number) => [formatNumber(v), 'Plays']} />
          <Bar dataKey="plays" radius={[6, 6, 0, 0]}>
            {data.map((d) => (
              <Cell key={d.label} fill={highlight && d.plays === peak && peak > 0 ? INDIGO_DARK : INDIGO} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function TemporalCharts({ stats }: { stats: ListeningStats }) {
  const hours = Array.from({ length: 24 }, (_, h) => ({ label: hourLabel(h).slice(0, 2), plays: stats.plays_by_hour[String(h)] ?? 0 }))
  const weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => ({ label: d, plays: stats.plays_by_weekday[d] ?? 0 }))
  const months = Object.entries(stats.plays_by_month).map(([label, plays]) => ({ label, plays }))
  if (stats.total_plays === 0) return <EmptyState title="No plays to chart" />

  const peakHour = hours.reduce((a, b) => (b.plays > a.plays ? b : a))
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title="Plays by hour (UTC)" subtitle={`Busiest hour: ${hourLabel(Number(peakHour.label))} UTC`} className="lg:col-span-2">
        <PeakBars data={hours} />
      </Card>
      <Card title="Plays by weekday (UTC)">
        <PeakBars data={weekdays} />
      </Card>
      <Card title="Plays by month (UTC)">
        <PeakBars data={months} highlight={false} />
      </Card>
    </div>
  )
}
