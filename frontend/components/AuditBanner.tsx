'use client'

import { useState } from 'react'
import type { IngestAudit } from '@/lib/types'
import { describeReason, formatNumber } from '@/lib/format'

function Tile({ label, value, tone, hint }: { label: string; value: number; tone: 'ok' | 'warn' | 'bad' | 'neutral'; hint: string }) {
  const tones = {
    ok: 'border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-100',
    warn: 'border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-100',
    bad: 'border-red-300 bg-red-50 text-red-900 dark:border-red-800 dark:bg-red-950 dark:text-red-100',
    neutral: 'border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800',
  }
  return (
    <div className={`rounded-xl border p-4 ${tones[tone]}`}>
      <p className="text-2xl font-semibold tabular-nums">{formatNumber(value)}</p>
      <p className="text-sm font-medium">{label}</p>
      <p className="text-xs opacity-75">{hint}</p>
    </div>
  )
}

export default function AuditBanner({ audit }: { audit: IngestAudit }) {
  const [open, setOpen] = useState(false)
  const reasons = new Map<string, number[]>()
  for (const r of audit.rejections) reasons.set(r.reason, [...(reasons.get(r.reason) ?? []), r.row])

  return (
    <section aria-label="Data-quality audit" className="sonora-card rounded-2xl border p-6">
      <h2 className="text-base font-semibold">Data-quality audit</h2>
      <p className="text-sm text-muted">
        {formatNumber(audit.total_rows)} rows read from the {audit.source_format.toUpperCase()} file.
        {audit.modified_rows > 0 && ` ${formatNumber(audit.modified_rows)} accepted rows were normalized, for example by converting time zones.`}
      </p>
      <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Tile label="Accepted rows" value={audit.accepted_rows} tone="ok" hint="Used in the analysis" />
        <Tile label="Exact duplicates dropped" value={audit.exact_duplicates_dropped} tone="neutral" hint="Identical rows, removed" />
        <Tile
          label="Likely duplicates flagged"
          value={audit.likely_duplicates_flagged}
          tone={audit.likely_duplicates_flagged ? 'warn' : 'neutral'}
          hint={`Same track within ${audit.duplicate_window_seconds}s, left out`}
        />
        <Tile label="Rejected rows" value={audit.rejected_rows} tone={audit.rejected_rows ? 'bad' : 'neutral'} hint="Failed validation" />
      </div>

      {audit.rejected_rows > 0 && (
        <div className="mt-4">
          <button
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            className="text-sm font-medium text-indigo-700 underline-offset-2 hover:underline dark:text-indigo-300"
          >
            {open ? 'Hide' : 'Show'} rejection reasons
          </button>
          {open && (
            <ul className="mt-2 space-y-1 text-sm">
              {[...reasons.entries()].map(([reason, rows]) => (
                <li key={reason}>
                  <span className="font-medium">{describeReason(reason)}</span>: {rows.length} row{rows.length === 1 ? '' : 's'}
                  <span className="text-muted">
                    {' '}(rows {rows.slice(0, 8).join(', ')}{rows.length > 8 ? ', …' : ''})
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
