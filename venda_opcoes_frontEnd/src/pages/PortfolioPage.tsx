import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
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
import { fmtBRL, fmtDate, fmtPct } from '@/utils/format'
import { Plus, Save } from 'lucide-react'

export function PortfolioPage({ onOpenAnalyzer }: { onOpenAnalyzer: (ticker: string) => void }) {
  const qc = useQueryClient()
  const { data: portfolio } = useQuery({ queryKey: ['portfolio'], queryFn: api.getPortfolio })
  const { data: trades = [] } = useQuery({ queryKey: ['trades'], queryFn: api.getTrades })

  const [msg, setMsg] = useState('')
  const [posForm, setPosForm] = useState({
    ticker: 'PETR4',
    quantity: '0',
    avg_price: '0',
    available_for_coverage: '0',
    preservation_preference: 'HIGH',
    min_otm_probability: '90',
    min_premium_yield: '0.5',
  })

  const [tradeForm, setTradeForm] = useState({
    underlying: 'PETR4',
    option_symbol: '',
    strike: '',
    expiration_date: '',
    contracts: '1',
    premium_per_share: '',
    exercise_style: 'EUROPEAN',
  })

  const savePos = useMutation({
    mutationFn: () =>
      api.upsertPortfolio({
        ticker: posForm.ticker.toUpperCase(),
        quantity: Number(posForm.quantity),
        avg_price: Number(posForm.avg_price),
        available_for_coverage: Number(posForm.available_for_coverage),
        preservation_preference: posForm.preservation_preference,
        min_otm_probability: Number(posForm.min_otm_probability) / 100,
        min_premium_yield: Number(posForm.min_premium_yield) / 100,
      }),
    onSuccess: () => {
      setMsg(`Posição ${posForm.ticker.toUpperCase()} atualizada.`)
      qc.invalidateQueries({ queryKey: ['portfolio'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
      qc.invalidateQueries({ queryKey: ['assets'] })
    },
    onError: (e: Error) => setMsg(`Erro: ${e.message}`),
  })

  const addTrade = useMutation({
    mutationFn: () =>
      api.createTrade({
        underlying: tradeForm.underlying.toUpperCase(),
        option_symbol: tradeForm.option_symbol.toUpperCase(),
        strike: Number(tradeForm.strike),
        expiration_date: tradeForm.expiration_date,
        contracts: Number(tradeForm.contracts),
        premium_per_share: Number(tradeForm.premium_per_share),
        exercise_style: tradeForm.exercise_style,
      }),
    onSuccess: () => {
      setMsg(`Operação ${tradeForm.option_symbol.toUpperCase()} registrada para monitoramento.`)
      setTradeForm({ ...tradeForm, option_symbol: '', strike: '', premium_per_share: '' })
      qc.invalidateQueries({ queryKey: ['trades'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
    },
    onError: (e: Error) => setMsg(`Erro: ${e.message}`),
  })

  const updateTradeStatus = useMutation({
    mutationFn: ({ id, status }: { id: number; status: string }) => api.updateTrade(id, { status }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['trades'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
    },
  })

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">Carteira & Operações</h1>
        <p className="text-xs text-slate-400">
          Ativos iniciais cadastrados: PETR4, BBSE3, ABCB4, ITSA4, TAEE3, CPFE3 e TIMS3. Informe suas quantidades e preços médios reais.
        </p>
      </div>

      {msg && <NoticeBanner tone="info" messages={[msg]} />}

      {portfolio && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <KpiCard
            label="Valor de Mercado"
            value={portfolio.total_market_value !== null ? fmtBRL(portfolio.total_market_value) : '—'}
          />
          <KpiCard label="Custo Base Total" value={fmtBRL(portfolio.total_cost_basis)} />
          <KpiCard label="Ativos na Carteira" value={`${portfolio.total_assets}`} tone="sky" />
          <KpiCard
            label="Ativos com Opções Carregadas"
            value={`${portfolio.assets_with_options}`}
            tone="emerald"
          />
        </div>
      )}

      {/* Edit / Add Position */}
      <Card>
        <CardHeader>
          <CardTitle>Cadastrar / Editar Posição</CardTitle>
          <CardDescription>Clique em uma linha da tabela abaixo para preencher automaticamente</CardDescription>
        </CardHeader>
        <CardContent className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
          <div>
            <Label>Ticker</Label>
            <Input value={posForm.ticker} onChange={(e) => setPosForm({ ...posForm, ticker: e.target.value })} />
          </div>
          <div>
            <Label>Qtd. Ações</Label>
            <Input
              type="number"
              value={posForm.quantity}
              onChange={(e) => setPosForm({ ...posForm, quantity: e.target.value })}
            />
          </div>
          <div>
            <Label>Preço Médio</Label>
            <Input
              type="number"
              step="0.01"
              value={posForm.avg_price}
              onChange={(e) => setPosForm({ ...posForm, avg_price: e.target.value })}
            />
          </div>
          <div>
            <Label>Disp. Cobertura</Label>
            <Input
              type="number"
              value={posForm.available_for_coverage}
              onChange={(e) => setPosForm({ ...posForm, available_for_coverage: e.target.value })}
            />
          </div>
          <div>
            <Label>Preservação</Label>
            <Select
              value={posForm.preservation_preference}
              onChange={(e) => setPosForm({ ...posForm, preservation_preference: e.target.value })}
            >
              <option value="HIGH">Alta</option>
              <option value="MEDIUM">Média</option>
              <option value="LOW">Baixa</option>
            </Select>
          </div>
          <div>
            <Label>P(OTM) Mín %</Label>
            <Input
              type="number"
              value={posForm.min_otm_probability}
              onChange={(e) => setPosForm({ ...posForm, min_otm_probability: e.target.value })}
            />
          </div>
          <div>
            <Label>Yield Mín %</Label>
            <Input
              type="number"
              step="0.1"
              value={posForm.min_premium_yield}
              onChange={(e) => setPosForm({ ...posForm, min_premium_yield: e.target.value })}
            />
          </div>
          <div className="flex items-end">
            <Button className="w-full" onClick={() => savePos.mutate()} disabled={savePos.isPending}>
              <Save className="h-3.5 w-3.5" />
              Salvar
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Positions Table */}
      <Card>
        <CardHeader>
          <CardTitle>Posições Monitoradas</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
              <tr>
                <th className="py-2 pr-2">Ticker</th>
                <th className="py-2 pr-2 text-right">Qtd.</th>
                <th className="py-2 pr-2 text-right">Cobertura</th>
                <th className="py-2 pr-2 text-right">Contratos Máx.</th>
                <th className="py-2 pr-2 text-right">PM</th>
                <th className="py-2 pr-2 text-right">Spot</th>
                <th className="py-2 pr-2 text-right">Valor Merc.</th>
                <th className="py-2 pr-2 text-right">Opções</th>
                <th className="py-2 pr-2">Qualidade</th>
                <th className="py-2 text-right">Ação</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {(portfolio?.positions ?? []).map((p) => (
                <tr
                  key={p.ticker}
                  className="cursor-pointer hover:bg-slate-800/40"
                  onClick={() =>
                    setPosForm({
                      ticker: p.ticker,
                      quantity: String(p.quantity),
                      avg_price: String(p.avg_price),
                      available_for_coverage: String(p.available_for_coverage),
                      preservation_preference: p.preservation_preference,
                      min_otm_probability: String(Math.round(p.min_otm_probability * 100)),
                      min_premium_yield: String((p.min_premium_yield * 100).toFixed(2)),
                    })
                  }
                >
                  <td className="num py-2 pr-2 font-semibold text-slate-100">
                    {p.ticker}
                    <div className="font-sans text-[10px] font-normal text-slate-500">{p.asset_name}</div>
                  </td>
                  <td className="num py-2 pr-2 text-right">{p.quantity.toLocaleString('pt-BR')}</td>
                  <td className="num py-2 pr-2 text-right">{p.available_for_coverage.toLocaleString('pt-BR')}</td>
                  <td className="num py-2 pr-2 text-right text-sky-400">{p.max_contracts}</td>
                  <td className="num py-2 pr-2 text-right">{p.avg_price > 0 ? fmtBRL(p.avg_price) : '—'}</td>
                  <td className="num py-2 pr-2 text-right">{fmtBRL(p.current_price)}</td>
                  <td className="num py-2 pr-2 text-right">{p.market_value !== null ? fmtBRL(p.market_value) : '—'}</td>
                  <td className="py-2 pr-2 text-right">
                    <Badge variant={p.has_options ? 'emerald' : 'slate'}>
                      {p.has_options ? `${p.options_count} séries` : 'Sem cadeia'}
                    </Badge>
                  </td>
                  <td className="py-2 pr-2">
                    <DataQualityBadge quality={p.data_quality} />
                  </td>
                  <td className="py-2 text-right">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={(e) => {
                        e.stopPropagation()
                        onOpenAnalyzer(p.ticker)
                      }}
                    >
                      Analisar
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* Trade Journal */}
      <Card>
        <CardHeader>
          <CardTitle>Diário de Operações (Monitoramento de Covered Calls)</CardTitle>
          <CardDescription>Registre suas vendas de CALL para acompanhar vencimentos e alertas</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
            <div>
              <Label>Ativo</Label>
              <Input
                value={tradeForm.underlying}
                onChange={(e) => setTradeForm({ ...tradeForm, underlying: e.target.value })}
              />
            </div>
            <div>
              <Label>Opção</Label>
              <Input
                placeholder="PETRF400"
                value={tradeForm.option_symbol}
                onChange={(e) => setTradeForm({ ...tradeForm, option_symbol: e.target.value })}
              />
            </div>
            <div>
              <Label>Strike</Label>
              <Input
                type="number"
                step="0.01"
                value={tradeForm.strike}
                onChange={(e) => setTradeForm({ ...tradeForm, strike: e.target.value })}
              />
            </div>
            <div>
              <Label>Vencimento</Label>
              <Input
                type="date"
                value={tradeForm.expiration_date}
                onChange={(e) => setTradeForm({ ...tradeForm, expiration_date: e.target.value })}
              />
            </div>
            <div>
              <Label>Contratos</Label>
              <Input
                type="number"
                value={tradeForm.contracts}
                onChange={(e) => setTradeForm({ ...tradeForm, contracts: e.target.value })}
              />
            </div>
            <div>
              <Label>Prêmio/un</Label>
              <Input
                type="number"
                step="0.01"
                value={tradeForm.premium_per_share}
                onChange={(e) => setTradeForm({ ...tradeForm, premium_per_share: e.target.value })}
              />
            </div>
            <div>
              <Label>Estilo</Label>
              <Select
                value={tradeForm.exercise_style}
                onChange={(e) => setTradeForm({ ...tradeForm, exercise_style: e.target.value })}
              >
                <option value="EUROPEAN">Europeia</option>
                <option value="AMERICAN">Americana</option>
              </Select>
            </div>
            <div className="flex items-end">
              <Button className="w-full" onClick={() => addTrade.mutate()} disabled={addTrade.isPending}>
                <Plus className="h-3.5 w-3.5" />
                Registrar
              </Button>
            </div>
          </div>

          {trades.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                  <tr>
                    <th className="py-2 pr-2">Opção</th>
                    <th className="py-2 pr-2">Ativo</th>
                    <th className="py-2 pr-2 text-right">Strike</th>
                    <th className="py-2 pr-2 text-right">Qtd.</th>
                    <th className="py-2 pr-2 text-right">Prêmio Líq.</th>
                    <th className="py-2 pr-2 text-right">Vencimento</th>
                    <th className="py-2 pr-2">Status</th>
                    <th className="py-2 text-right">Atualizar</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {trades.map((t) => (
                    <tr key={t.id}>
                      <td className="num py-2 pr-2 font-semibold">{t.option_symbol}</td>
                      <td className="py-2 pr-2">{t.underlying}</td>
                      <td className="num py-2 pr-2 text-right">{fmtBRL(t.strike)}</td>
                      <td className="num py-2 pr-2 text-right">{t.contracts} cts</td>
                      <td className="num py-2 pr-2 text-right text-emerald-400">{fmtBRL(t.net_premium)}</td>
                      <td className="num py-2 pr-2 text-right">{fmtDate(t.expiration_date)}</td>
                      <td className="py-2 pr-2">
                        <Badge
                          variant={
                            t.status === 'OPEN'
                              ? 'sky'
                              : t.status === 'CLOSED_OTM'
                                ? 'emerald'
                                : 'rose'
                          }
                        >
                          {t.status}
                        </Badge>
                      </td>
                      <td className="py-2 text-right">
                        <Select
                          className="h-7 w-32 text-[11px]"
                          value={t.status}
                          onChange={(e) =>
                            updateTradeStatus.mutate({ id: t.id, status: e.target.value })
                          }
                        >
                          <option value="OPEN">OPEN</option>
                          <option value="CLOSED_OTM">CLOSED_OTM</option>
                          <option value="EXERCISED_ITM">EXERCISED_ITM</option>
                          <option value="BOUGHT_BACK">BOUGHT_BACK</option>
                        </Select>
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
