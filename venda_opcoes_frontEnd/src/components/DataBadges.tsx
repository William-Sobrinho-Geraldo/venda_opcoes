import React from 'react'
import { Badge } from '@/components/ui/primitives'
import type { DataQuality } from '@/types/api'
import { AlertTriangle, Info } from 'lucide-react'

const QUALITY_MAP: Record<DataQuality, { label: string; variant: 'emerald' | 'sky' | 'amber' | 'slate' | 'rose' }> = {
  REAL_TIME: { label: 'Tempo Real', variant: 'emerald' },
  DELAYED: { label: 'Com Atraso', variant: 'sky' },
  HISTORICAL: { label: 'Histórico', variant: 'amber' },
  MANUAL: { label: 'Manual', variant: 'slate' },
  UNAVAILABLE: { label: 'Indisponível', variant: 'rose' },
}

export function DataQualityBadge({
  quality,
  source,
  isSimulated,
}: {
  quality: DataQuality
  source?: string
  isSimulated?: boolean
}) {
  const cfg = QUALITY_MAP[quality] ?? QUALITY_MAP.UNAVAILABLE
  return (
    <div className="inline-flex flex-wrap items-center gap-1.5">
      <Badge variant={cfg.variant}>{cfg.label}</Badge>
      {isSimulated && <Badge variant="amber">Simulado / Teórico</Badge>}
      {source && source !== 'none' && (
        <span className="text-[10px] font-mono text-slate-500">{source}</span>
      )}
    </div>
  )
}

export function NoticeBanner({
  tone = 'warning',
  title,
  messages,
}: {
  tone?: 'warning' | 'info'
  title?: string
  messages: string[]
}) {
  if (!messages.length) return null
  const isWarn = tone === 'warning'
  return (
    <div
      className={`flex gap-2.5 rounded-lg border px-3 py-2.5 text-xs ${
        isWarn
          ? 'border-amber-500/30 bg-amber-500/10 text-amber-200'
          : 'border-sky-500/30 bg-sky-500/10 text-sky-200'
      }`}
    >
      {isWarn ? (
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
      ) : (
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
      )}
      <div className="space-y-1">
        {title && <p className="font-semibold">{title}</p>}
        {messages.map((m, i) => (
          <p key={i} className="leading-relaxed opacity-90">
            {m}
          </p>
        ))}
      </div>
    </div>
  )
}

export function KpiCard({
  label,
  value,
  sub,
  tone = 'default',
  icon,
}: {
  label: string
  value: string
  sub?: string
  tone?: 'default' | 'emerald' | 'amber' | 'rose' | 'sky'
  icon?: React.ReactNode
}) {
  const valueTone = {
    default: 'text-slate-100',
    emerald: 'text-emerald-400',
    amber: 'text-amber-400',
    rose: 'text-rose-400',
    sky: 'text-sky-400',
  }[tone]

  return (
    <div className="rounded-lg border border-slate-800/90 bg-slate-900/75 p-3.5">
      <div className="flex items-center justify-between">
        <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
          {label}
        </span>
        {icon && <span className="text-slate-500">{icon}</span>}
      </div>
      <div className={`num mt-1.5 text-xl font-semibold tracking-tight ${valueTone}`}>{value}</div>
      {sub && <p className="mt-1 text-[11px] text-slate-400">{sub}</p>}
    </div>
  )
}
