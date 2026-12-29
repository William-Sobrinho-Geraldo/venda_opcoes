import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useMutation, useQuery } from '@tanstack/react-query'
import {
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
import { fmtBRL, fmtNum, fmtPct } from '@/utils/format'
import type {
  CoveredCallResponse,
  MonteCarloResponse,
  ProbabilityResponse,
  StrikesSimulationResponse,
} from '@/types/api'
import { AlertTriangle, Calculator, Play, ShieldAlert } from 'lucide-react'

interface SimFormValues {
  ticker: string
  spot_price: number
  avg_price: number
  strike: number
  business_days: number
  premium_per_share: number
  shares_quantity: number
  contracts_quantity: number
  volatility_pct: number
  risk_free_pct: number
  exercise_style: 'EUROPEAN' | 'AMERICAN'
  expected_dividend: number
  days_to_ex_div: number
  mc_method: 'gbm' | 'bootstrap'
  num_simulations: number
  brokerage: number
  tax_rate_pct: number
  use_theoretical_if_missing: boolean
}

export function SimulatorPage({
  selectedTicker,
  onSelectTicker,
}: {
  selectedTicker: string
  onSelectTicker: (t: string) => void
}) {
  const { data: assets = [] } = useQuery({ queryKey: ['assets'], queryFn: api.getAssets })
  const { data: history } = useQuery({
    queryKey: ['asset-history', selectedTicker],
    queryFn: () => api.getAssetHistory(selectedTicker),
    enabled: Boolean(selectedTicker),
  })

  const { register, handleSubmit, setValue, watch } = useForm<SimFormValues>({
    defaultValues: {
      ticker: selectedTicker,
      spot_price: 38.0,
      avg_price: 35.0,
      strike: 39.9,
      business_days: 21,
      premium_per_share: 0.72,
      shares_quantity: 1000,
      contracts_quantity: 10,
      volatility_pct: 30.0,
      risk_free_pct: 13.25,
      exercise_style: 'EUROPEAN',
      expected_dividend: 0,
      days_to_ex_div: 0,
      mc_method: 'gbm',
      num_simulations: 10000,
      brokerage: 0,
      tax_rate_pct: 15,
      use_theoretical_if_missing: true,
    },
  })

  const [probRes, setProbRes] = useState<ProbabilityResponse | null>(null)
  const [mcRes, setMcRes] = useState<MonteCarloResponse | null>(null)
  const [ccRes, setCcRes] = useState<CoveredCallResponse | null>(null)
  const [strikesRes, setStrikesRes] = useState<StrikesSimulationResponse | null>(null)
  const [errMsg, setErrMsg] = useState<string>('')

  // Populate real loaded spot/HV automatically when available
  useEffect(() => {
    setValue('ticker', selectedTicker)
    if (history?.asset.current_price) {
      const sp = Number(history.asset.current_price.toFixed(2))
      setValue('spot_price', sp)
      setValue('strike', Number((sp * 1.05).toFixed(2)))
    }
    if (history?.volatility.hv_60) {
      setValue('volatility_pct', Number((history.volatility.hv_60 * 100).toFixed(2)))
    }
  }, [selectedTicker, history, setValue])

  const runAll = useMutation({
    mutationFn: async (v: SimFormValues) => {
      setErrMsg('')
      const sigma = Number(v.volatility_pct) / 100
      const r = Number(v.risk_free_pct) / 100
      const discDivs =
        v.expected_dividend > 0 && v.days_to_ex_div > 0
          ? [{ amount_per_share: Number(v.expected_dividend), days_to_ex_date: Number(v.days_to_ex_div) }]
          : []

      const [p, m, c, s] = await Promise.all([
        api.runProbability({
          ticker: v.ticker,
          spot_price: Number(v.spot_price),
          strike: Number(v.strike),
          business_days: Number(v.business_days),
          risk_free_rate: r,
          volatility: sigma,
          market_option_price: Number(v.premium_per_share) > 0 ? Number(v.premium_per_share) : null,
          discrete_dividends: discDivs,
          num_simulations: Number(v.num_simulations),
        }),
        api.runMonteCarlo({
          ticker: v.ticker,
          spot_price: Number(v.spot_price),
          strike: Number(v.strike),
          business_days: Number(v.business_days),
          risk_free_rate: r,
          volatility: sigma,
          volatility_source: 'manual_or_hv',
          discrete_dividends: discDivs,
          num_simulations: Number(v.num_simulations),
          method: v.mc_method,
        }),
        api.runCoveredCall({
          ticker: v.ticker,
          spot_price: Number(v.spot_price),
          avg_acquisition_price: Number(v.avg_price),
          strike: Number(v.strike),
          business_days: Number(v.business_days),
          premium_per_share: Number(v.premium_per_share),
          shares_quantity: Number(v.shares_quantity),
          contracts_quantity: Number(v.contracts_quantity),
          exercise_style: v.exercise_style,
          risk_free_rate: r,
          volatility: sigma,
          expected_dividends_per_share: Number(v.expected_dividend),
          days_to_ex_dividend: v.days_to_ex_div > 0 ? Number(v.days_to_ex_div) : null,
          brokerage_per_order: Number(v.brokerage),
          income_tax_rate: Number(v.tax_rate_pct) / 100,
        }),
        api.runStrikes({
          ticker: v.ticker,
          spot_price: Number(v.spot_price),
          business_days: Number(v.business_days),
          contracts_quantity: Number(v.contracts_quantity),
          risk_free_rate: r,
          use_theoretical_if_missing: v.use_theoretical_if_missing,
          otm_offsets_pct: [1, 2, 3, 4, 5, 6, 8, 10],
          num_simulations: 10000,
        }),
      ])
      return { p, m, c, s }
    },
    onSuccess: ({ p, m, c, s }) => {
      setProbRes(p)
      setMcRes(m)
      setCcRes(c)
      setStrikesRes(s)
    },
    onError: (e: Error) => setErrMsg(e.message),
  })

  const activeTicker = watch('ticker')

  const strikeChartData = (strikesRes?.rows ?? []).map((r) => ({
    label: `${r.otm_distance_pct.toFixed(1)}%`,
    strike: r.strike,
    probOtm: Number((r.prob_otm * 100).toFixed(2)),
    probItm: Number((r.prob_itm * 100).toFixed(2)),
    probTouch: Number((r.prob_touch * 100).toFixed(2)),
    yieldPct: r.premium_return_pct ?? 0,
  }))

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">
            Simulador Quantitativo & Calculadora de Covered Call
          </h1>
          <p className="text-xs text-slate-400">
            Monte Carlo (GBM e Bootstrap), comparação entre metodologias, payoff, recompra e múltiplos strikes.
          </p>
        </div>
        {mcRes && (
          <DataQualityBadge
            quality={mcRes.meta.quality}
            source={mcRes.meta.source}
            isSimulated={mcRes.meta.is_simulated}
          />
        )}
      </div>

      {/* Form Panel */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Calculator className="h-4 w-4 text-emerald-400" />
            Parâmetros da Simulação
          </CardTitle>
          <CardDescription>
            Todos os cálculos financeiros são executados no motor Python/SciPy do backend.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={handleSubmit((vals) => runAll.mutate(vals))}
            className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6"
          >
            <div>
              <Label>Ativo</Label>
              <Select
                {...register('ticker')}
                onChange={(e) => {
                  onSelectTicker(e.target.value)
                  setValue('ticker', e.target.value)
                }}
              >
                {assets.map((a) => (
                  <option key={a.ticker} value={a.ticker}>
                    {a.ticker}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label>Spot (R$)</Label>
              <Input type="number" step="0.01" {...register('spot_price', { valueAsNumber: true })} />
            </div>
            <div>
              <Label>Preço Médio (R$)</Label>
              <Input type="number" step="0.01" {...register('avg_price', { valueAsNumber: true })} />
            </div>
            <div>
              <Label>Strike (R$)</Label>
              <Input type="number" step="0.01" {...register('strike', { valueAsNumber: true })} />
            </div>
            <div>
              <Label>Dias Úteis</Label>
              <Input type="number" {...register('business_days', { valueAsNumber: true })} />
            </div>
            <div>
              <Label>Prêmio/Ação (R$)</Label>
              <Input
                type="number"
                step="0.01"
                {...register('premium_per_share', { valueAsNumber: true })}
              />
            </div>

            <div>
              <Label>Qtd. Ações</Label>
              <Input type="number" step="100" {...register('shares_quantity', { valueAsNumber: true })} />
            </div>
            <div>
              <Label>Contratos (x100)</Label>
              <Input type="number" {...register('contracts_quantity', { valueAsNumber: true })} />
            </div>
            <div>
              <Label>Volatilidade (% a.a.)</Label>
              <Input type="number" step="0.1" {...register('volatility_pct', { valueAsNumber: true })} />
            </div>
            <div>
              <Label>Taxa Livre Risco (%)</Label>
              <Input type="number" step="0.05" {...register('risk_free_pct', { valueAsNumber: true })} />
            </div>
            <div>
              <Label>Estilo Exercício</Label>
              <Select {...register('exercise_style')}>
                <option value="EUROPEAN">Europeia</option>
                <option value="AMERICAN">Americana</option>
              </Select>
            </div>
            <div>
              <Label>Método Monte Carlo</Label>
              <Select {...register('mc_method')}>
                <option value="gbm">GBM (Browniano)</option>
                <option value="bootstrap">Bootstrap Histórico</option>
              </Select>
            </div>

            <div>
              <Label>Provento Esp. (R$)</Label>
              <Input
                type="number"
                step="0.01"
                {...register('expected_dividend', { valueAsNumber: true })}
              />
            </div>
            <div>
              <Label>Pregões até Data-Ex</Label>
              <Input type="number" {...register('days_to_ex_div', { valueAsNumber: true })} />
            </div>
            <div>
              <Label>Simulações MC</Label>
              <Input
                type="number"
                step="1000"
                {...register('num_simulations', { valueAsNumber: true })}
              />
            </div>
            <div>
              <Label>Corretagem (R$)</Label>
              <Input type="number" step="0.5" {...register('brokerage', { valueAsNumber: true })} />
            </div>
            <div>
              <Label>Alíquota IR (%)</Label>
              <Input type="number" step="1" {...register('tax_rate_pct', { valueAsNumber: true })} />
            </div>
            <div className="flex items-end">
              <Button type="submit" className="w-full" disabled={runAll.isPending}>
                <Play className="h-3.5 w-3.5" />
                {runAll.isPending ? 'Calculando...' : 'Executar Análise'}
              </Button>
            </div>

            <div className="col-span-full flex items-center gap-2 pt-1 text-xs text-slate-400">
              <input
                id="theo-toggle"
                type="checkbox"
                className="accent-emerald-500"
                {...register('use_theoretical_if_missing')}
              />
              <label htmlFor="theo-toggle">
                Permitir tabela teórica Black-Scholes (1%–10% OTM) caso não exista cadeia real carregada para{' '}
                <strong className="text-slate-200">{activeTicker}</strong> (claramente identificada como simulada).
              </label>
            </div>
          </form>
        </CardContent>
      </Card>

      {errMsg && <NoticeBanner tone="warning" title="Erro na simulação" messages={[errMsg]} />}

      {/* KPI Results */}
      {mcRes && ccRes && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <KpiCard
            label="Prob. OTM (MC)"
            value={fmtPct(mcRes.prob_otm, 2, true)}
            sub="Manter ações"
            tone="emerald"
          />
          <KpiCard
            label="Prob. ITM (MC)"
            value={fmtPct(mcRes.prob_itm, 2, true)}
            sub="Risco entrega"
            tone={mcRes.prob_itm > 0.25 ? 'rose' : 'amber'}
          />
          <KpiCard
            label="Prob. Toque"
            value={fmtPct(mcRes.prob_touch, 2, true)}
            sub="P(max(S_t) >= K)"
            tone="amber"
          />
          <KpiCard
            label="Prêmio Líquido"
            value={fmtBRL(ccRes.net_premium)}
            sub={`Bruto: ${fmtBRL(ccRes.gross_premium)}`}
            tone="emerald"
          />
          <KpiCard
            label="Retorno Prêmio"
            value={fmtPct(ccRes.premium_return_on_capital_pct)}
            sub={`Anualiz.: ${fmtPct(ccRes.annualized_premium_return_pct)}`}
            tone="sky"
          />
          <KpiCard
            label="Breakeven (Spot)"
            value={fmtBRL(ccRes.breakeven_vs_spot)}
            sub={`vs PM: ${fmtBRL(ccRes.breakeven_vs_avg_price)}`}
          />
        </div>
      )}

      {/* Early Exercise Alert */}
      {ccRes && (
        <div
          className={`flex items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-xs ${
            ccRes.early_exercise_alert.risk_level === 'HIGH'
              ? 'border-rose-500/40 bg-rose-500/10 text-rose-200'
              : ccRes.early_exercise_alert.risk_level === 'MEDIUM'
                ? 'border-amber-500/40 bg-amber-500/10 text-amber-200'
                : 'border-slate-700 bg-slate-900/70 text-slate-300'
          }`}
        >
          {ccRes.early_exercise_alert.risk_level === 'HIGH' ? (
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          ) : (
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          )}
          <div>
            <span className="mr-2 font-semibold">
              Risco de Exercício Antecipado: {ccRes.early_exercise_alert.risk_level}
            </span>
            <span className="opacity-90">{ccRes.early_exercise_alert.message}</span>
          </div>
        </div>
      )}

      {/* Monte Carlo Distribution + Method Comparison */}
      {mcRes && probRes && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Distribuição de Preços no Vencimento ({mcRes.method_label})</CardTitle>
              <CardDescription>
                {mcRes.num_simulations.toLocaleString('pt-BR')} trajetórias · Verde = OTM (≤ {fmtBRL(mcRes.strike)}) · Vermelho = ITM (&gt; {fmtBRL(mcRes.strike)})
              </CardDescription>
            </CardHeader>
            <CardContent className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={mcRes.histogram}>
                  <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="midpoint"
                    stroke="#64748b"
                    fontSize={10}
                    tickFormatter={(v) => `R$${Number(v).toFixed(0)}`}
                  />
                  <YAxis stroke="#64748b" fontSize={10} unit="%" />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 11 }}
                    formatter={(val: number) => [`${val.toFixed(2)}%`, 'Frequência']}
                    labelFormatter={(v) => `Preço: ${fmtBRL(Number(v))}`}
                  />
                  <ReferenceLine
                    x={mcRes.strike}
                    stroke="#f59e0b"
                    strokeWidth={2}
                    strokeDasharray="4 4"
                    label={{ value: `Strike`, fill: '#f59e0b', fontSize: 10 }}
                  />
                  <Bar dataKey="density_pct" radius={[2, 2, 0, 0]}>
                    {mcRes.histogram.map((bin, idx) => (
                      <Cell key={idx} fill={bin.is_itm ? '#ef4444' : '#10b981'} fillOpacity={0.8} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
              <div className="mt-2 grid grid-cols-4 gap-2 text-center text-[11px] sm:grid-cols-8">
                {[
                  ['Média', mcRes.mean_terminal],
                  ['P5', mcRes.percentiles.p5],
                  ['P10', mcRes.percentiles.p10],
                  ['P25', mcRes.percentiles.p25],
                  ['Mediana', mcRes.percentiles.p50],
                  ['P75', mcRes.percentiles.p75],
                  ['P90', mcRes.percentiles.p90],
                  ['P95', mcRes.percentiles.p95],
                ].map(([lbl, val]) => (
                  <div key={String(lbl)} className="rounded bg-slate-950/70 px-1.5 py-1">
                    <div className="text-[9px] uppercase text-slate-500">{lbl}</div>
                    <div className="num font-medium text-slate-200">{fmtBRL(Number(val))}</div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Comparativo de Probabilidades</CardTitle>
              <CardDescription>
                Metodologias distintas mantidas separadas para máxima transparência
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {probRes.estimates.map((e) => (
                <div key={e.method_key} className="rounded border border-slate-800 bg-slate-950/60 p-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-100">{e.method_label}</span>
                    <span className="num text-[10px] text-slate-500">
                      σ={e.volatility_used !== null ? fmtPct(e.volatility_used, 1, true) : '—'}
                    </span>
                  </div>
                  <div className="mt-1.5 grid grid-cols-3 gap-2 text-center">
                    <div>
                      <div className="text-[10px] text-slate-500">P(OTM)</div>
                      <div className="num font-semibold text-emerald-400">
                        {fmtPct(e.prob_otm, 1, true)}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-500">P(ITM)</div>
                      <div className="num font-semibold text-rose-400">
                        {fmtPct(e.prob_itm, 1, true)}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-500">Toque</div>
                      <div className="num font-semibold text-amber-400">
                        {e.prob_touch !== null ? fmtPct(e.prob_touch, 1, true) : '—'}
                      </div>
                    </div>
                  </div>
                  <p className="mt-1 text-[10px] text-slate-500">{e.notes}</p>
                </div>
              ))}
              <p className="rounded border border-sky-500/20 bg-sky-500/5 p-2 text-[10px] leading-relaxed text-sky-200">
                {probRes.delta_explanation}
              </p>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Payoff + OTM/ITM Outcomes + Buyback Scenarios */}
      {ccRes && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Curva de Payoff no Vencimento</CardTitle>
              <CardDescription>Covered Call vs Buy and Hold (posição coberta)</CardDescription>
            </CardHeader>
            <CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={ccRes.payoff_curve}>
                  <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                  <XAxis dataKey="price" stroke="#64748b" fontSize={10} tickFormatter={(v) => `R$${v}`} />
                  <YAxis stroke="#64748b" fontSize={10} tickFormatter={(v) => `R$${v}`} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 11 }}
                    formatter={(v: number) => fmtBRL(v)}
                  />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <ReferenceLine y={0} stroke="#475569" />
                  <Line type="monotone" dataKey="covered_call_pnl" name="Covered Call" stroke="#10b981" dot={false} strokeWidth={2} />
                  <Line type="monotone" dataKey="buy_and_hold_pnl" name="Buy & Hold" stroke="#64748b" dot={false} strokeDasharray="4 4" />
                </LineChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Cenários de Recompra Antecipada</CardTitle>
              <CardDescription>
                Simulação Black-Scholes com choques de preço, passagem do tempo e IV
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                  <tr>
                    <th className="py-1.5 pr-2">Cenário</th>
                    <th className="py-1.5 pr-2 text-right">Spot Hip.</th>
                    <th className="py-1.5 pr-2 text-right">Recompra/un</th>
                    <th className="py-1.5 pr-2 text-right">P&L Líq.</th>
                    <th className="py-1.5 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {ccRes.buyback_scenarios.map((sc, i) => (
                    <tr key={i}>
                      <td className="py-1.5 pr-2 text-slate-200">{sc.label}</td>
                      <td className="num py-1.5 pr-2 text-right">{fmtBRL(sc.hypothetical_spot)}</td>
                      <td className="num py-1.5 pr-2 text-right">{fmtBRL(sc.estimated_buyback_per_share, 3)}</td>
                      <td
                        className={`num py-1.5 pr-2 text-right font-semibold ${
                          sc.net_pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'
                        }`}
                      >
                        {fmtBRL(sc.net_pnl)}
                      </td>
                      <td className="py-1.5 text-right">
                        <Badge
                          variant={
                            sc.scenario_type === 'PROFIT'
                              ? 'emerald'
                              : sc.scenario_type === 'LOSS'
                                ? 'rose'
                                : 'amber'
                          }
                        >
                          {sc.scenario_type === 'PROFIT'
                            ? 'Lucro'
                            : sc.scenario_type === 'LOSS'
                              ? 'Prejuízo'
                              : 'Zero a Zero'}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-2.5 text-[10px] leading-relaxed text-slate-500">{ccRes.tax_disclaimer}</p>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Multi-Strike Simulator Table + Chart */}
      {strikesRes && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Simulador Comparativo de Strikes OTM — {strikesRes.ticker}</CardTitle>
                <CardDescription>
                  Modo: <strong>{strikesRes.mode === 'REAL_CHAIN' ? 'Cadeia Real Carregada' : 'Teórico (Black-Scholes HV)'}</strong> · {strikesRes.business_days} pregões · Vol: {fmtPct(strikesRes.volatility_used, 2, true)} ({strikesRes.volatility_source})
                </CardDescription>
              </div>
              <DataQualityBadge
                quality={strikesRes.meta.quality}
                source={strikesRes.meta.source}
                isSimulated={strikesRes.mode !== 'REAL_CHAIN'}
              />
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {strikesRes.meta.warnings.length > 0 && (
              <NoticeBanner tone="warning" messages={strikesRes.meta.warnings} />
            )}

            {strikesRes.rows.length > 0 && (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                      <tr>
                        <th className="py-2 pr-2">Contrato / Tipo</th>
                        <th className="py-2 pr-2 text-right">Strike</th>
                        <th className="py-2 pr-2 text-right">Dist. OTM</th>
                        <th className="py-2 pr-2 text-right">Prêmio Ref.</th>
                        <th className="py-2 pr-2 text-right">Ret. Prêmio</th>
                        <th className="py-2 pr-2 text-right">P(ITM)</th>
                        <th className="py-2 pr-2 text-right">P(OTM)</th>
                        <th className="py-2 pr-2 text-right">P(Toque)</th>
                        <th className="py-2 pr-2 text-right">Ret. Anualiz.</th>
                        <th className="py-2 text-right">Risco Exerc.</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {strikesRes.rows.map((r, i) => (
                        <tr
                          key={i}
                          className="cursor-pointer hover:bg-slate-800/50"
                          onClick={() => {
                            setValue('strike', r.strike)
                            if (r.premium_used) setValue('premium_per_share', Number(r.premium_used.toFixed(2)))
                          }}
                        >
                          <td className="num py-2 pr-2">
                            {r.symbol ?? <span className="text-amber-400">Teórico</span>}
                          </td>
                          <td className="num py-2 pr-2 text-right font-semibold">{fmtBRL(r.strike)}</td>
                          <td className="num py-2 pr-2 text-right text-sky-300">{fmtPct(r.otm_distance_pct)}</td>
                          <td className="num py-2 pr-2 text-right text-emerald-300">
                            {fmtBRL(r.premium_used, 3)}
                            <span className="ml-1 text-[9px] text-slate-500">({r.premium_source})</span>
                          </td>
                          <td className="num py-2 pr-2 text-right">{fmtPct(r.premium_return_pct)}</td>
                          <td className="num py-2 pr-2 text-right text-rose-400">{fmtPct(r.prob_itm, 1, true)}</td>
                          <td className="num py-2 pr-2 text-right font-semibold text-emerald-400">
                            {fmtPct(r.prob_otm, 1, true)}
                          </td>
                          <td className="num py-2 pr-2 text-right text-amber-400">
                            {fmtPct(r.prob_touch, 1, true)}
                          </td>
                          <td className="num py-2 pr-2 text-right">{fmtPct(r.annualized_return_pct)}</td>
                          <td className="py-2 text-right">
                            <Badge
                              variant={
                                r.exercise_risk_label.includes('MUITO BAIXO') || r.exercise_risk_label === 'BAIXO'
                                  ? 'emerald'
                                  : r.exercise_risk_label === 'MODERADO'
                                    ? 'amber'
                                    : 'rose'
                              }
                            >
                              {r.exercise_risk_label}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={strikeChartData}>
                      <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                      <XAxis dataKey="label" stroke="#64748b" fontSize={10} />
                      <YAxis stroke="#64748b" fontSize={10} unit="%" />
                      <Tooltip
                        contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 11 }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Line type="monotone" dataKey="probOtm" name="P(OTM) %" stroke="#10b981" strokeWidth={2} />
                      <Line type="monotone" dataKey="probItm" name="P(ITM) %" stroke="#ef4444" strokeWidth={2} />
                      <Line type="monotone" dataKey="probTouch" name="P(Toque) %" stroke="#f59e0b" strokeDasharray="4 4" />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <p className="text-[11px] text-slate-500">
                  Dica: clique em qualquer linha da tabela para carregar o strike e o prêmio no formulário acima.
                </p>
              </>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
