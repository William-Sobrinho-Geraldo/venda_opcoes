import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/services/api'
import {
  Badge,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Label,
} from '@/components/ui/primitives'
import { DataQualityBadge, NoticeBanner } from '@/components/DataBadges'
import { fmtBRL, fmtDate, fmtNum, fmtPct } from '@/utils/format'
import { Award } from 'lucide-react'

export function RankingPage() {
  const [minOtmProbPct, setMinOtmProbPct] = useState(90)
  const [minYieldPct, setMinYieldPct] = useState(0.4)
  const [minOtmDistPct, setMinOtmDistPct] = useState(2.0)
  const [maxBdays, setMaxBdays] = useState(45)
  const [onlyCovered, setOnlyCovered] = useState(false)

  const [weights, setWeights] = useState({
    otm_probability: 0.30,
    premium_yield: 0.22,
    otm_distance: 0.14,
    liquidity: 0.14,
    spread: 0.10,
    early_exercise_safety: 0.05,
    dividend_safety: 0.05,
  })

  const { data, isLoading } = useQuery({
    queryKey: ['ranking', minOtmProbPct, minYieldPct, minOtmDistPct, maxBdays, onlyCovered, weights],
    queryFn: () =>
      api.postRankingCustom(weights, {
        min_otm_probability: minOtmProbPct / 100,
        min_premium_yield_pct: minYieldPct,
        min_otm_distance_pct: minOtmDistPct,
        max_business_days: maxBdays,
        only_portfolio_covered: onlyCovered,
      }),
  })

  return (
    <div className="space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight text-slate-100">
          <Award className="h-5 w-5 text-emerald-400" />
          Ranking de Oportunidades
        </h1>
        <p className="text-xs text-slate-400">
          Índice de Atratividade da Covered Call (0–100) — equilibra retorno, preservação das ações, liquidez, spread e risco de exercício antecipado.
        </p>
      </div>

      {/* Filters */}
      <Card>
        <CardHeader>
          <CardTitle>Filtros do Investidor (Configuráveis)</CardTitle>
          <CardDescription>
            Defina sua probabilidade mínima desejada de terminar OTM (ex.: 90%, 95%, 97%) e retorno mínimo.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <div>
              <Label>P(OTM) Mínima (%)</Label>
              <Input
                type="number"
                step="1"
                value={minOtmProbPct}
                onChange={(e) => setMinOtmProbPct(Number(e.target.value))}
              />
            </div>
            <div>
              <Label>Retorno Mín. Prêmio (%)</Label>
              <Input
                type="number"
                step="0.1"
                value={minYieldPct}
                onChange={(e) => setMinYieldPct(Number(e.target.value))}
              />
            </div>
            <div>
              <Label>Distância OTM Mín. (%)</Label>
              <Input
                type="number"
                step="0.5"
                value={minOtmDistPct}
                onChange={(e) => setMinOtmDistPct(Number(e.target.value))}
              />
            </div>
            <div>
              <Label>Prazo Máx. (pregões)</Label>
              <Input
                type="number"
                value={maxBdays}
                onChange={(e) => setMaxBdays(Number(e.target.value))}
              />
            </div>
            <div className="flex items-end gap-2 pb-1 text-xs text-slate-300">
              <input
                id="only-cov"
                type="checkbox"
                className="accent-emerald-500"
                checked={onlyCovered}
                onChange={(e) => setOnlyCovered(e.target.checked)}
              />
              <label htmlFor="only-cov">Somente cobertas pela carteira</label>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 border-t border-slate-800 pt-3 sm:grid-cols-4 lg:grid-cols-7">
            {[
              ['otm_probability', 'Peso P(OTM)'],
              ['premium_yield', 'Peso Retorno'],
              ['otm_distance', 'Peso Dist. OTM'],
              ['liquidity', 'Peso Liquidez'],
              ['spread', 'Peso Spread'],
              ['early_exercise_safety', 'Peso Exerc. Ant.'],
              ['dividend_safety', 'Peso Dividendo'],
            ].map(([key, label]) => (
              <div key={key}>
                <Label>
                  {label}: {(weights[key as keyof typeof weights] * 100).toFixed(0)}%
                </Label>
                <input
                  type="range"
                  min={0}
                  max={0.6}
                  step={0.02}
                  className="mt-1 w-full accent-emerald-500"
                  value={weights[key as keyof typeof weights]}
                  onChange={(e) =>
                    setWeights({ ...weights, [key]: Number(e.target.value) })
                  }
                />
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {data?.meta.warnings.length ? (
        <NoticeBanner tone="warning" messages={data.meta.warnings} />
      ) : null}

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Oportunidades Ranqueadas</CardTitle>
              <CardDescription>
                {data?.total_evaluated ?? 0} contratos avaliados · {data?.filtered_out ?? 0} filtrados
              </CardDescription>
            </div>
            {data && (
              <DataQualityBadge quality={data.meta.quality} source={data.meta.source} />
            )}
          </div>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="py-6 text-xs text-slate-400">Calculando ranking...</p>
          ) : !data?.opportunities.length ? (
            <p className="py-6 text-center text-xs text-slate-400">
              Nenhuma oportunidade real encontrada com os filtros selecionados. Tente reduzir P(OTM) mínima ou importar cadeias de opções.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                  <tr>
                    <th className="py-2 pr-2">#</th>
                    <th className="py-2 pr-2">Opção</th>
                    <th className="py-2 pr-2">Ativo</th>
                    <th className="py-2 pr-2 text-right">Strike</th>
                    <th className="py-2 pr-2 text-right">Dist. OTM</th>
                    <th className="py-2 pr-2 text-right">Venc.</th>
                    <th className="py-2 pr-2 text-right">Prêmio</th>
                    <th className="py-2 pr-2 text-right">Yield</th>
                    <th className="py-2 pr-2 text-right">Anualiz.</th>
                    <th className="py-2 pr-2 text-right">P(OTM)</th>
                    <th className="py-2 pr-2 text-right">Spread</th>
                    <th className="py-2 pr-2">Risco Antec.</th>
                    <th className="py-2 text-right">Índice</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {data.opportunities.map((o) => (
                    <tr key={o.symbol} className="hover:bg-slate-800/40">
                      <td className="num py-2 pr-2 text-slate-500">{o.rank}</td>
                      <td className="num py-2 pr-2 font-semibold text-slate-100">{o.symbol}</td>
                      <td className="py-2 pr-2">{o.underlying}</td>
                      <td className="num py-2 pr-2 text-right">{fmtBRL(o.strike)}</td>
                      <td className="num py-2 pr-2 text-right text-sky-300">{fmtPct(o.otm_distance_pct)}</td>
                      <td className="num py-2 pr-2 text-right text-slate-400">
                        {fmtDate(o.expiration_date)} ({o.business_days}d)
                      </td>
                      <td className="num py-2 pr-2 text-right text-emerald-300">
                        {fmtBRL(o.premium_used, 3)}
                      </td>
                      <td className="num py-2 pr-2 text-right">{fmtPct(o.premium_yield_pct)}</td>
                      <td className="num py-2 pr-2 text-right">{fmtPct(o.annualized_yield_pct)}</td>
                      <td className="num py-2 pr-2 text-right font-semibold text-emerald-400">
                        {fmtPct(o.prob_otm, 1, true)}
                      </td>
                      <td className="num py-2 pr-2 text-right text-slate-400">
                        {o.spread_pct !== null ? fmtPct(o.spread_pct, 1) : '—'}
                      </td>
                      <td className="py-2 pr-2">
                        <Badge
                          variant={
                            o.early_exercise_risk === 'HIGH'
                              ? 'rose'
                              : o.early_exercise_risk === 'MEDIUM'
                                ? 'amber'
                                : 'emerald'
                          }
                        >
                          {o.early_exercise_risk}
                        </Badge>
                      </td>
                      <td className="num py-2 text-right text-sm font-bold text-emerald-400">
                        {fmtNum(o.attractiveness_index, 1)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {data?.methodology_explanation && (
            <p className="mt-3 rounded border border-slate-800 bg-slate-950/60 p-2.5 text-[11px] text-slate-400">
              {data.methodology_explanation}
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
