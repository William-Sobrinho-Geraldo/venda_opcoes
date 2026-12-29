import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '@/services/api'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Label,
  Select,
} from '@/components/ui/primitives'
import { DataQualityBadge, KpiCard, NoticeBanner } from '@/components/DataBadges'
import { fmtBRL, fmtDate, fmtNum, fmtPct } from '@/utils/format'
import type { BacktestResponse } from '@/types/api'
import { Play } from 'lucide-react'

export function BacktestingPage({
  selectedTicker,
  onSelectTicker,
}: {
  selectedTicker: string
  onSelectTicker: (t: string) => void
}) {
  const { data: assets = [] } = useQuery({ queryKey: ['assets'], queryFn: api.getAssets })

  const [params, setParams] = useState({
    otm_distance_pct: 5,
    days_to_expiration: 21,
    launch_frequency_days: 21,
    selection_criterion: 'closest_otm',
    reinvest_premiums: false,
    mode: 'auto',
    volatility_window: 60,
    initial_shares: 1000,
    risk_free_pct: 13.25,
  })
  const [result, setResult] = useState<BacktestResponse | null>(null)
  const [errMsg, setErrMsg] = useState('')

  const runBt = useMutation({
    mutationFn: () =>
      api.runBacktest({
        ticker: selectedTicker,
        otm_distance_pct: Number(params.otm_distance_pct),
        days_to_expiration: Number(params.days_to_expiration),
        launch_frequency_days: Number(params.launch_frequency_days),
        selection_criterion: params.selection_criterion,
        reinvest_premiums: params.reinvest_premiums,
        mode: params.mode,
        volatility_window: Number(params.volatility_window),
        initial_shares: Number(params.initial_shares),
        risk_free_rate: Number(params.risk_free_pct) / 100,
      }),
    onSuccess: (res) => {
      setErrMsg('')
      setResult(res)
    },
    onError: (e: Error) => {
      setResult(null)
      setErrMsg(e.message)
    },
  })

  const calibrationChart =
    result?.calibration?.[0]?.calibration_bins.map((b) => ({
      bin: b.bin_label,
      previsto: Number((b.predicted_mean * 100).toFixed(1)),
      observado: Number((b.observed_rate * 100).toFixed(1)),
      count: b.count,
    })) ?? []

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">
            Backtesting & Calibração Estatística
          </h1>
          <p className="text-xs text-slate-400">
            Comparação histórica Covered Call vs Buy and Hold, taxa de exercício e Brier Score sem look-ahead bias.
          </p>
        </div>
        {result && (
          <DataQualityBadge
            quality={result.meta.quality}
            source={result.meta.source}
            isSimulated={result.is_synthetic}
          />
        )}
      </div>

      {/* Config */}
      <Card>
        <CardContent className="grid grid-cols-2 gap-3 p-4 sm:grid-cols-5">
          <div>
            <Label>Ativo</Label>
            <Select value={selectedTicker} onChange={(e) => onSelectTicker(e.target.value)}>
              {assets.map((a) => (
                <option key={a.ticker} value={a.ticker}>
                  {a.ticker}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Label>Distância OTM (%)</Label>
            <Input
              type="number"
              step="0.5"
              value={params.otm_distance_pct}
              onChange={(e) => setParams({ ...params, otm_distance_pct: Number(e.target.value) })}
            />
          </div>
          <div>
            <Label>Dias Úteis (DTE)</Label>
            <Input
              type="number"
              value={params.days_to_expiration}
              onChange={(e) => setParams({ ...params, days_to_expiration: Number(e.target.value) })}
            />
          </div>
          <div>
            <Label>Frequência (pregões)</Label>
            <Input
              type="number"
              value={params.launch_frequency_days}
              onChange={(e) =>
                setParams({ ...params, launch_frequency_days: Number(e.target.value) })
              }
            />
          </div>
          <div>
            <Label>Fonte de Prêmios</Label>
            <Select
              value={params.mode}
              onChange={(e) => setParams({ ...params, mode: e.target.value })}
            >
              <option value="auto">Automático (Real → Sintético)</option>
              <option value="historical_options">Somente Opções Reais (COTAHIST/CSV)</option>
              <option value="synthetic_model">Sintético (BS c/ HV passada)</option>
            </Select>
          </div>
          <div>
            <Label>Critério de Seleção</Label>
            <Select
              value={params.selection_criterion}
              onChange={(e) => setParams({ ...params, selection_criterion: e.target.value })}
            >
              <option value="closest_otm">Strike mais próximo do % OTM</option>
              <option value="highest_premium_in_range">Maior prêmio na faixa</option>
            </Select>
          </div>
          <div>
            <Label>Janela HV (pregões)</Label>
            <Input
              type="number"
              value={params.volatility_window}
              onChange={(e) => setParams({ ...params, volatility_window: Number(e.target.value) })}
            />
          </div>
          <div>
            <Label>Ações Iniciais</Label>
            <Input
              type="number"
              step="100"
              value={params.initial_shares}
              onChange={(e) => setParams({ ...params, initial_shares: Number(e.target.value) })}
            />
          </div>
          <div className="flex items-end gap-2 pb-1 text-xs text-slate-300">
            <input
              id="reinv"
              type="checkbox"
              className="accent-emerald-500"
              checked={params.reinvest_premiums}
              onChange={(e) => setParams({ ...params, reinvest_premiums: e.target.checked })}
            />
            <label htmlFor="reinv">Reinvestir prêmios</label>
          </div>
          <div className="flex items-end">
            <Button className="w-full" onClick={() => runBt.mutate()} disabled={runBt.isPending}>
              <Play className="h-3.5 w-3.5" />
              {runBt.isPending ? 'Executando...' : 'Rodar Backtest'}
            </Button>
          </div>
        </CardContent>
      </Card>

      {errMsg && <NoticeBanner tone="warning" title="Backtest não executado" messages={[errMsg]} />}
      {result?.meta.warnings.length ? (
        <NoticeBanner tone="warning" title="Aviso de Metodologia" messages={result.meta.warnings} />
      ) : null}

      {result && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <KpiCard
              label="Operações"
              value={`${result.total_trades}`}
              sub={`${result.trades_otm} OTM · ${result.trades_itm} ITM`}
            />
            <KpiCard
              label="Taxa de Exercício"
              value={fmtPct(result.exercise_rate_pct)}
              sub={`${result.times_delivered} entrega(s)`}
              tone={result.exercise_rate_pct > 25 ? 'rose' : 'emerald'}
            />
            <KpiCard
              label="Prêmio Médio"
              value={fmtBRL(result.avg_premium_per_share, 3)}
              sub={`Yield médio: ${fmtPct(result.avg_premium_yield_pct)}`}
              tone="sky"
            />
            <KpiCard
              label="Prêmios Acumulados"
              value={fmtBRL(result.cumulative_premiums_total)}
              sub={`Yield acum.: ${fmtPct(result.cumulative_premium_yield_pct)}`}
              tone="emerald"
            />
            <KpiCard
              label="Retorno Covered Call"
              value={fmtPct(result.strategy_return_pct)}
              sub={fmtBRL(result.strategy_final_value)}
              tone={result.strategy_return_pct >= 0 ? 'emerald' : 'rose'}
            />
            <KpiCard
              label="vs Buy & Hold"
              value={fmtPct(result.excess_return_pct)}
              sub={`B&H: ${fmtPct(result.buy_hold_return_pct)}`}
              tone={result.excess_return_pct >= 0 ? 'emerald' : 'amber'}
            />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Evolução Patrimonial: Covered Call vs Buy & Hold</CardTitle>
                <CardDescription>Sem look-ahead bias · capital inicial idêntico</CardDescription>
              </CardHeader>
              <CardContent className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={result.equity_curve}>
                    <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                    <XAxis dataKey="date" stroke="#64748b" fontSize={10} tickFormatter={(v) => String(v).slice(2, 7)} />
                    <YAxis stroke="#64748b" fontSize={10} tickFormatter={(v) => `${(Number(v) / 1000).toFixed(0)}k`} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 11 }}
                      formatter={(v: number) => fmtBRL(v)}
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="strategy_value" name="Covered Call" stroke="#10b981" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="buy_hold_value" name="Buy & Hold" stroke="#64748b" strokeDasharray="4 4" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Prêmios Acumulados & Taxa de Exercício</CardTitle>
                <CardDescription>Evolução monetária acumulada e percentual histórico ITM</CardDescription>
              </CardHeader>
              <CardContent className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={result.equity_curve}>
                    <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                    <XAxis dataKey="date" stroke="#64748b" fontSize={10} tickFormatter={(v) => String(v).slice(2, 7)} />
                    <YAxis stroke="#64748b" fontSize={10} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 11 }}
                      formatter={(v: number, name: string) =>
                        name.includes('Taxa') ? `${v.toFixed(1)}%` : fmtBRL(v)
                      }
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Area type="monotone" dataKey="cumulative_premiums" name="Prêmios Acumulados" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.18} />
                  </AreaChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Resultado por Operação (P&L do Período)</CardTitle>
                <CardDescription>Verde = terminou OTM · Vermelho = exercício (ITM)</CardDescription>
              </CardHeader>
              <CardContent className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={result.trades}>
                    <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                    <XAxis dataKey="entry_date" stroke="#64748b" fontSize={9} tickFormatter={(v) => String(v).slice(2, 7)} />
                    <YAxis stroke="#64748b" fontSize={10} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 11 }}
                      formatter={(v: number) => fmtBRL(v)}
                    />
                    <ReferenceLine y={0} stroke="#475569" />
                    <Bar dataKey="strategy_pnl_period">
                      {result.trades.map((t, i) => (
                        <Cell key={i} fill={t.outcome === 'OTM' ? '#10b981' : '#ef4444'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Calibração dos Modelos (Brier Score)</CardTitle>
                <CardDescription>Quanto menor o Brier Score (0 = perfeito), melhor a calibração histórica</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="grid grid-cols-3 gap-2">
                  {result.calibration.map((c) => (
                    <div key={c.model_name} className="rounded border border-slate-800 bg-slate-950/70 p-2 text-center">
                      <div className="truncate text-[10px] text-slate-400">{c.model_name}</div>
                      <div className="num mt-0.5 text-base font-semibold text-sky-400">
                        {fmtNum(c.brier_score, 4)}
                      </div>
                      <div className="text-[9px] text-slate-500">LogLoss: {fmtNum(c.log_loss, 3)}</div>
                    </div>
                  ))}
                </div>
                <div className="h-36">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={calibrationChart}>
                      <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                      <XAxis dataKey="bin" stroke="#64748b" fontSize={10} />
                      <YAxis stroke="#64748b" fontSize={10} unit="%" />
                      <Tooltip
                        contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 11 }}
                      />
                      <Legend wrapperStyle={{ fontSize: 10 }} />
                      <Bar dataKey="previsto" name="Previsto (%)" fill="#38bdf8" />
                      <Bar dataKey="observado" name="Observado (%)" fill="#f59e0b" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Histórico Detalhado das Operações Simuladas</CardTitle>
            </CardHeader>
            <CardContent className="max-h-72 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 border-b border-slate-800 bg-slate-900 text-[10px] uppercase text-slate-400">
                  <tr>
                    <th className="py-2 pr-2">Entrada</th>
                    <th className="py-2 pr-2">Venc.</th>
                    <th className="py-2 pr-2">Contrato</th>
                    <th className="py-2 pr-2 text-right">Spot Ent.</th>
                    <th className="py-2 pr-2 text-right">Strike</th>
                    <th className="py-2 pr-2 text-right">Spot Venc.</th>
                    <th className="py-2 pr-2 text-right">Prêmio</th>
                    <th className="py-2 pr-2 text-right">P(ITM) HV</th>
                    <th className="py-2 text-right">Resultado</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {result.trades.map((t, i) => (
                    <tr key={i}>
                      <td className="num py-1.5 pr-2">{fmtDate(t.entry_date)}</td>
                      <td className="num py-1.5 pr-2">{fmtDate(t.expiry_date)}</td>
                      <td className="num py-1.5 pr-2 text-slate-300">{t.symbol}</td>
                      <td className="num py-1.5 pr-2 text-right">{fmtBRL(t.spot_entry)}</td>
                      <td className="num py-1.5 pr-2 text-right">{fmtBRL(t.strike)}</td>
                      <td className="num py-1.5 pr-2 text-right">{fmtBRL(t.spot_expiry)}</td>
                      <td className="num py-1.5 pr-2 text-right text-emerald-300">{fmtBRL(t.premium_received, 3)}</td>
                      <td className="num py-1.5 pr-2 text-right text-slate-400">
                        {t.predicted_prob_itm_hv !== null ? fmtPct(t.predicted_prob_itm_hv, 1, true) : '—'}
                      </td>
                      <td className="py-1.5 text-right">
                        <Badge variant={t.outcome === 'OTM' ? 'emerald' : 'rose'}>{t.outcome}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  )
}
