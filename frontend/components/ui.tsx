import type { ReactNode } from 'react'

export function Card({ title, subtitle, action, children, className = '' }: { title?: ReactNode; subtitle?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`sonora-card rounded-2xl border p-6 transition-colors duration-200 ${className}`}>
      {(title || action) && (
        <header className="mb-5 flex items-start justify-between gap-4">
          <div>
            {title && <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-plum">{title}</h2>}
            {subtitle && <p className="mt-1 text-sm leading-5 text-muted dark:text-muted">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  )
}

export function Skeleton({ className = '' }: { className?: string }) {
  return <div aria-hidden className={`animate-pulse rounded-xl bg-blush ${className}`} />
}

export function ErrorBanner({ message, title = 'Something went wrong', onRetry, onDismiss }: { message: string; title?: string; onRetry?: () => void; onDismiss?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-2xl border border-red-400/20 bg-red-950/30 p-4 text-sm text-red-100">
      <span aria-hidden className="mt-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-red-400/15 font-semibold text-red-300">!</span>
      <div className="min-w-0 flex-1"><p className="font-semibold">{title}</p><p className="mt-0.5 break-words text-red-200/75">{message}</p></div>
      <div className="flex shrink-0 gap-2">
        {onRetry && <button onClick={onRetry} className="sonora-focus rounded-lg border border-red-300/20 px-2.5 py-1.5 font-medium text-red-200 hover:bg-red-400/10">Retry</button>}
        {onDismiss && <button onClick={onDismiss} aria-label="Dismiss" className="sonora-focus rounded-lg px-2 py-1 text-lg leading-none text-red-200/70 hover:bg-red-400/10">×</button>}
      </div>
    </div>
  )
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="flex flex-col items-center rounded-2xl border border-dashed border-blush-border bg-white/[0.015] px-6 py-16 text-center">
    <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-full border border-blush-border bg-blush-soft text-muted">♪</div>
    <p className="text-base font-semibold text-plum">{title}</p>
    {children && <div className="mt-2 max-w-md text-sm leading-6 text-muted">{children}</div>}
    {action && <div className="mt-6">{action}</div>}
  </div>
}

export function InfoTip({ label, children }: { label: string; children: ReactNode }) {
  return <span className="group relative inline-flex">
    <button type="button" aria-label={label} className="sonora-focus flex h-5 w-5 items-center justify-center rounded-full border border-pink-300 text-xs text-muted transition hover:border-accent hover:text-accent">i</button>
    <span role="tooltip" className="pointer-events-none invisible absolute right-0 top-7 z-30 w-80 max-w-[85vw] rounded-xl border border-blush-border bg-plum p-3 text-left text-xs font-normal leading-5 text-plum opacity-0 shadow-2xl backdrop-blur-xl transition group-focus-within:visible group-focus-within:opacity-100 group-hover:visible group-hover:opacity-100">{children}</span>
  </span>
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return <div className="rounded-xl border border-white/[0.06] bg-blush-soft p-4">
    <p className="text-[10px] font-medium uppercase tracking-[0.12em] text-muted">{label}</p>
    <p className="mt-2 text-2xl font-semibold tracking-tight text-plum tabular-nums">{value}</p>
    {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
  </div>
}

export const chartTooltipStyle = {
  contentStyle: { borderRadius: 12, border: '1px solid rgba(190,24,93,.18)', fontSize: 12, background: 'rgba(255,255,255,.98)', color: '#2a1822', boxShadow: '0 16px 40px rgba(0,0,0,.35)' },
  labelStyle: { color: '#2a1822', fontWeight: 600 },
  itemStyle: { color: '#db2777' },
}

export const AXIS_TICK = { fontSize: 11, fill: '#71717a' }
