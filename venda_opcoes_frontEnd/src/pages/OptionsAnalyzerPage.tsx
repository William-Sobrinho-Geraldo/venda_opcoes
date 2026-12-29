import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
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
import { PlusCircle, RefreshCw, Upload } from 'lucide-react'

export function OptionsAnalyzerPage({
  selectedTicker,
  onSelectTicker,
}: {
  selectedTicker: string
  onSelectTicker: (t: string) => void
}) {
  const qc = useQueryClient()
  const [selectedExp, setSelectedExp] = useState<string>('')
  const [minOtm, setMinOtm] = useState<string>('')
  const [minVol, setMinVol] = useState<string>('')
  const [syncProvider, setSyncProvider] = useState<'auto' | 'brapi' | 'yahoo'>('auto')
  const [importMsg, setImportMsg] = useState<string>('')

  // Manual option form
  const [showManual, setShowManual] = useState(false)
  const [manualForm, setManualForm] = useState({
    symbol: '',
    strike: '',
    expiration_date: '',
    exercise_style: 'EUROPEAN',
    bid: '',
    ask: '',
    last_price: '',
    volume: '',
    open_interest: '',
    implied_volatility: '',
  })

  const { data: assets = [] } = useQuery({ queryKey: ['assets'], queryFn: api.getAssets })

  const { data: history } = useQuery({
    queryKey: ['asset-history', selectedTicker],
    queryFn: () => api.getAssetHistory(selectedTicker),
    enabled: Boolean(selectedTicker),
  })

  const { data: chain } = useQuery({
    queryKey: ['options-chain', selectedTicker, selectedExp, minOtm, minVol],
    queryFn: () =>
      api.getOptionsChain(selectedTicker, {
        expiration_date: selectedExp || undefined,
        option_type: 'CALL',
        min_otm_pct: minOtm ? Number(minOtm) : undefined,
        min_volume: minVol ? Number(minVol) : undefined,
      }),
    enabled: Boolean(selectedTicker),
  })

  const syncMut = useMutation({
    mutationFn: () => api.syncAsset(selectedTicker, '2y', syncProvider),
    onSuccess: (res) => {
      const warns = Array.isArray(res.warnings) && res.warnings.length ? ` | Avisos: ${res.warnings.join(' · ')}` : ''
      setImportMsg(
        `Sincronização ${String(res.status)} (${String(res.provider)}): ${String(res.bars_saved)} barras, ${String(res.events_saved)} proventos, ${String(res.options_saved)} opções.${warns}`,
      )
      qc.invalidateQueries({ queryKey: ['asset-history', selectedTicker] })
      qc.invalidateQueries({ queryKey: ['options-chain', selectedTicker] })
      qc.invalidateQueries({ queryKey: ['assets'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
    },
    onError: (e: Error) => setImportMsg(`Erro: ${e.message}`),
  })

  const cotahistMut = useMutation({
    mutationFn: (file: File) => api.uploadCotahist(file, assets.map((a) => a.ticker).join(',')),
    onSuccess: (res) => {
      setImportMsg(
        `COTAHIST ${String(res.status)}: ${String(res.stock_bars_imported)} barras ação, ${String(res.option_history_imported)} registros históricos de opções.`,
      )
      qc.invalidateQueries()
    },
    onError: (e: Error) => setImportMsg(`Erro COTAHIST: ${e.message}`),
  })

  const csvMut = useMutation({
    mutationFn: ({ kind, file }: { kind: 'prices' | 'options' | 'dividends'; file: File }) =>
      api.uploadCsv(kind, selectedTicker, file),
    onSuccess: (res) => {
      setImportMsg(`CSV importado com sucesso: ${JSON.stringify(res)}`)
      qc.invalidateQueries()
    },
    onError: (e: Error) => setImportMsg(`Erro CSV: ${e.message}`),
  })

  const manualMut = useMutation({
    mutationFn: () =>
      api.addManualOption({
        symbol: manualForm.symbol,
        underlying: selectedTicker,
        option_type: 'CALL',
        exercise_style: manualForm.exercise_style,
        strike: Number(manualForm.strike),
        expiration_date: manualForm.expiration_date,
        bid: manualForm.bid ? Number(manualForm.bid) : null,
        ask: manualForm.ask ? Number(manualForm.ask) : null,
        last_price: manualForm.last_price ? Number(manualForm.last_price) : null,
        volume: manualForm.volume ? Number(manualForm.volume) : null,
        open_interest: manualForm.open_interest ? Number(manualForm.open_interest) : null,
        implied_volatility: manualForm.implied_volatility
          ? Number(manualForm.implied_volatility) / 100
          : null,
      }),
    onSuccess: () => {
      setShowManual(false)
      setImportMsg(`Opção manual ${manualForm.symbol.toUpperCase()} salva.`)
      qc.invalidateQueries({ queryKey: ['options-chain', selectedTicker] })
    },
    onError: (e: Error) => setImportMsg(`Erro opção manual: ${e.message}`),
  })

  const vol = history?.volatility
  const volChartData = (history?.volatility_series ?? []).map((p) => ({
    date: p.trade_date.slice(5),
    hv30: p.hv_30 !== null ? Number((p.hv_30 * 100).toFixed(2)) : null,
    hv60: p.hv_60 !== null ? Number((p.hv_60 * 100).toFixed(2)) : null,
    hv90: p.hv_90 !== null ? Number((p.hv_90 * 100).toFixed(2)) : null,
    hv252: p.hv_252 !== null ? Number((p.hv_252 * 100).toFixed(2)) : null,
  }))

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">
            Analisador de Opções e Volatilidade
          </h1>
          <p className="text-xs text-slate-400">
            Cotações, janelas de volatilidade histórica (log-retornos), gregas e importação B3.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="w-36">
            <Select
              value={selectedTicker}
              onChange={(e) => {
                onSelectTicker(e.target.value)
                setSelectedExp('')
              }}
            >
              {assets.map((a) => (
                <option key={a.ticker} value={a.ticker}>
                  {a.ticker}
                </option>
              ))}
            </Select>
          </div>
          <div className="w-40">
            <Select
              value={syncProvider}
              onChange={(e) => setSyncProvider(e.target.value as 'auto' | 'brapi' | 'yahoo')}
              title="Fonte de dados"
            >
              <option value="auto">Auto (Brapi → Yahoo)</option>
              <option value="brapi">Somente brapi.dev</option>
              <option value="yahoo">Somente Yahoo (.SA)</option>
            </Select>
          </div>
          <Button onClick={() => syncMut.mutate()} disabled={syncMut.isPending}>
            <RefreshCw className={`h-3.5 w-3.5 ${syncMut.isPending ? 'animate-spin' : ''}`} />
            Sincronizar {selectedTicker}
          </Button>
          <Button variant="secondary" onClick={() => setShowManual((v) => !v)}>
            <PlusCircle className="h-3.5 w-3.5" />
            Opção Manual
          </Button>
        </div>
      </div>

      {importMsg && <NoticeBanner tone="info" title="Status de dados" messages={[importMsg]} />}
      {history?.meta.warnings?.length ? (
        <NoticeBanner tone="warning" messages={history.meta.warnings} />
      ) : null}

      {/* Data Import Toolbar */}
      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 p-3">
          <span className="flex items-center gap-1.5 text-xs font-medium text-slate-300">
            <Upload className="h-3.5 w-3.5 text-emerald-400" />
            Importar Arquivos B3 / CSV:
          </span>
          <label className="cursor-pointer rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:bg-slate-700">
            COTAHIST (.TXT / .ZIP)
            <input
              type="file"
              accept=".txt,.zip"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (f) cotahistMut.mutate(f)
              }}
            />
          </label>
          <label className="cursor-pointer rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:bg-slate-700">
            CSV Preços ({selectedTicker})
            <input
              type="file"
              accept=".csv"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (f) csvMut.mutate({ kind: 'prices', file: f })
              }}
            />
          </label>
          <label className="cursor-pointer rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:bg-slate-700">
            CSV Opções ({selectedTicker})
            <input
              type="file"
              accept=".csv"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (f) csvMut.mutate({ kind: 'options', file: f })
              }}
            />
          </label>
          <label className="cursor-pointer rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:bg-slate-700">
            CSV Proventos ({selectedTicker})
            <input
              type="file"
              accept=".csv"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (f) csvMut.mutate({ kind: 'dividends', file: f })
              }}
            />
          </label>
          <span className="ml-auto text-[11px] text-slate-500">
            Histórico de opções no banco: <strong className="num text-slate-300">{chain?.historical_records_count ?? 0}</strong> registros
          </span>
        </CardContent>
      </Card>

      {/* Manual Option Entry */}
      {showManual && (
        <Card className="border-emerald-500/40">
          <CardHeader>
            <CardTitle>Cadastrar Cotação Manual de CALL ({selectedTicker})</CardTitle>
            <CardDescription>Marcada automaticamente com indicador de qualidade MANUAL</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <div>
              <Label>Ticker Opção</Label>
              <Input
                placeholder="PETRF400"
                value={manualForm.symbol}
                onChange={(e) => setManualForm({ ...manualForm, symbol: e.target.value })}
              />
            </div>
            <div>
              <Label>Strike (R$)</Label>
              <Input
                type="number"
                step="0.01"
                value={manualForm.strike}
                onChange={(e) => setManualForm({ ...manualForm, strike: e.target.value })}
              />
            </div>
            <div>
              <Label>Vencimento</Label>
              <Input
                type="date"
                value={manualForm.expiration_date}
                onChange={(e) => setManualForm({ ...manualForm, expiration_date: e.target.value })}
              />
            </div>
            <div>
              <Label>Estilo</Label>
              <Select
                value={manualForm.exercise_style}
                onChange={(e) => setManualForm({ ...manualForm, exercise_style: e.target.value })}
              >
                <option value="EUROPEAN">Europeia</option>
                <option value="AMERICAN">Americana</option>
              </Select>
            </div>
            <div>
              <Label>Bid (R$)</Label>
              <Input
                type="number"
                step="0.01"
                value={manualForm.bid}
                onChange={(e) => setManualForm({ ...manualForm, bid: e.target.value })}
              />
            </div>
            <div>
              <Label>Ask (R$)</Label>
              <Input
                type="number"
                step="0.01"
                value={manualForm.ask}
                onChange={(e) => setManualForm({ ...manualForm, ask: e.target.value })}
              />
            </div>
            <div>
              <Label>Último (R$)</Label>
              <Input
                type="number"
                step="0.01"
                value={manualForm.last_price}
                onChange={(e) => setManualForm({ ...manualForm, last_price: e.target.value })}
              />
            </div>
            <div>
              <Label>Volume</Label>
              <Input
                type="number"
                value={manualForm.volume}
                onChange={(e) => setManualForm({ ...manualForm, volume: e.target.value })}
              />
            </div>
            <div>
              <Label>IV (% a.a. opcional)</Label>
              <Input
                type="number"
                step="0.1"
                placeholder="32.5"
                value={manualForm.implied_volatility}
                onChange={(e) => setManualForm({ ...manualForm, implied_volatility: e.target.value })}
              />
            </div>
            <div className="flex items-end">
              <Button className="w-full" onClick={() => manualMut.mutate()} disabled={manualMut.isPending}>
                Salvar Opção
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Spot & Volatility KPI Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <KpiCard
          label="Cotação Atual"
          value={fmtBRL(history?.asset.current_price)}
          sub={history?.asset.data_quality}
          tone="sky"
        />
        <KpiCard label="HV 30d" value={fmtPct(vol?.hv_30, 2, true)} sub="Retornos log" />
        <KpiCard label="HV 60d" value={fmtPct(vol?.hv_60, 2, true)} sub="Retornos log" />
        <KpiCard label="HV 90d" value={fmtPct(vol?.hv_90, 2, true)} sub="Retornos log" />
        <KpiCard label="HV 180d" value={fmtPct(vol?.hv_180, 2, true)} sub="Retornos log" />
        <KpiCard label="HV 252d" value={fmtPct(vol?.hv_252, 2, true)} sub={`${vol?.sample_size ?? 0} pregões`} />
      </div>

      {/* Volatility Chart + Dividends */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <div className="flex items-center justify-between">
              <div>
                <CardTitle>Evolução da Volatilidade Histórica Anualizada (% a.a.)</CardTitle>
                <CardDescription>
                  Janelas de 30, 60, 90 e 252 pregões (base B3: 252 dias úteis)
                </CardDescription>
              </div>
              {history && (
                <DataQualityBadge quality={history.meta.quality} source={history.meta.source} />
              )}
            </div>
          </CardHeader>
          <CardContent className="h-64">
            {volChartData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-slate-500">
                Importe histórico de preços (mínimo 31 pregões) para exibir o gráfico de volatilidade.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={volChartData}>
                  <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                  <XAxis dataKey="date" stroke="#64748b" fontSize={10} />
                  <YAxis stroke="#64748b" fontSize={10} unit="%" />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 11 }}
                  />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Line type="monotone" dataKey="hv30" name="HV 30" stroke="#10b981" dot={false} strokeWidth={1.8} />
                  <Line type="monotone" dataKey="hv60" name="HV 60" stroke="#38bdf8" dot={false} strokeWidth={1.6} />
                  <Line type="monotone" dataKey="hv90" name="HV 90" stroke="#f59e0b" dot={false} strokeWidth={1.4} />
                  <Line type="monotone" dataKey="hv252" name="HV 252" stroke="#a78bfa" dot={false} strokeWidth={1.4} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Dividendos, JCP e Eventos</CardTitle>
            <CardDescription>Datas-ex relevantes para risco de exercício antecipado</CardDescription>
          </CardHeader>
          <CardContent className="max-h-64 overflow-y-auto">
            {!history?.events.length ? (
              <p className="text-xs text-slate-500">Nenhum evento corporativo carregado.</p>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                  <tr>
                    <th className="py-1.5">Data-Ex</th>
                    <th className="py-1.5">Tipo</th>
                    <th className="py-1.5 text-right">Valor</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {history.events.slice(0, 18).map((ev) => (
                    <tr key={ev.id}>
                      <td className="num py-1.5 text-slate-300">{fmtDate(ev.ex_date)}</td>
                      <td className="py-1.5">
                        <Badge variant={ev.event_type === 'JCP' ? 'sky' : 'emerald'}>
                          {ev.event_type}
                        </Badge>
                      </td>
                      <td className="num py-1.5 text-right font-medium text-emerald-400">
                        {fmtBRL(ev.amount, 4)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Options Chain Table */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <CardTitle>Cadeia de CALLs — {selectedTicker}</CardTitle>
              <CardDescription>
                Volatilidade implícita e gregas identificadas separadamente da volatilidade histórica
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-end gap-2">
              <div className="w-36">
                <Label>Vencimento</Label>
                <Select value={selectedExp} onChange={(e) => setSelectedExp(e.target.value)}>
                  <option value="">Mais próximo</option>
                  {(chain?.expirations ?? []).map((d) => (
                    <option key={d} value={d}>
                      {fmtDate(d)}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="w-24">
                <Label>OTM Mín %</Label>
                <Input
                  type="number"
                  step="0.5"
                  placeholder="0"
                  value={minOtm}
                  onChange={(e) => setMinOtm(e.target.value)}
                />
              </div>
              <div className="w-28">
                <Label>Vol. Mín</Label>
                <Input
                  type="number"
                  placeholder="0"
                  value={minVol}
                  onChange={(e) => setMinVol(e.target.value)}
                />
              </div>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {chain?.meta.warnings?.length ? (
            <div className="mb-3">
              <NoticeBanner tone="warning" messages={chain.meta.warnings} />
            </div>
          ) : null}

          {!chain?.contracts.length ? (
            <p className="py-6 text-center text-xs text-slate-400">
              Nenhuma opção carregada para este vencimento/filtro. Sincronize com brapi.dev, importe COTAHIST/CSV ou adicione manualmente.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="py-2 pr-2">Ticker</th>
                    <th className="py-2 pr-2">Estilo</th>
                    <th className="py-2 pr-2 text-right">Strike</th>
                    <th className="py-2 pr-2 text-right">Dist. OTM</th>
                    <th className="py-2 pr-2 text-right">Bid</th>
                    <th className="py-2 pr-2 text-right">Ask</th>
                    <th className="py-2 pr-2 text-right">Último</th>
                    <th className="py-2 pr-2 text-right">IV</th>
                    <th className="py-2 pr-2 text-right">Delta</th>
                    <th className="py-2 pr-2 text-right">Theta/d</th>
                    <th className="py-2 pr-2 text-right">Vega</th>
                    <th className="py-2 pr-2 text-right">Volume</th>
                    <th className="py-2 text-right">Qualidade</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {chain.contracts.map((c) => (
                    <tr key={c.symbol} className="hover:bg-slate-800/40">
                      <td className="num py-2 pr-2 font-semibold text-slate-100">{c.symbol}</td>
                      <td className="py-2 pr-2">
                        <Badge variant={c.exercise_style === 'AMERICAN' ? 'amber' : 'slate'}>
                          {c.exercise_style === 'AMERICAN' ? 'AM' : c.exercise_style === 'EUROPEAN' ? 'EU' : '?'}
                        </Badge>
                      </td>
                      <td className="num py-2 pr-2 text-right">{fmtBRL(c.strike)}</td>
                      <td
                        className={`num py-2 pr-2 text-right ${
                          (c.otm_distance_pct ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                        }`}
                      >
                        {fmtPct(c.otm_distance_pct)}
                      </td>
                      <td className="num py-2 pr-2 text-right text-emerald-300">{fmtBRL(c.bid)}</td>
                      <td className="num py-2 pr-2 text-right text-slate-300">{fmtBRL(c.ask)}</td>
                      <td className="num py-2 pr-2 text-right">{fmtBRL(c.last_price)}</td>
                      <td className="num py-2 pr-2 text-right text-sky-300">
                        {c.implied_volatility !== null ? fmtPct(c.implied_volatility, 1, true) : '—'}
                      </td>
                      <td className="num py-2 pr-2 text-right">{fmtNum(c.delta, 3)}</td>
                      <td className="num py-2 pr-2 text-right text-rose-300">{fmtNum(c.theta, 4)}</td>
                      <td className="num py-2 pr-2 text-right">{fmtNum(c.vega, 4)}</td>
                      <td className="num py-2 pr-2 text-right text-slate-400">
                        {c.volume !== null ? c.volume.toLocaleString('pt-BR', { maximumFractionDigits: 0 }) : '—'}
                      </td>
                      <td className="py-2 text-right">
                        <DataQualityBadge quality={c.data_quality} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
