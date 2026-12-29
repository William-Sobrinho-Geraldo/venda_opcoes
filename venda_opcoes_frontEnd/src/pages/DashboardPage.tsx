import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/services/api'
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Button, Badge } from '@/components/ui/primitives'
import { DataQualityBadge, KpiCard, NoticeBanner } from '@/components/DataBadges'
import { fmtBRL, fmtDate, fmtPct } from '@/utils/format'
import {
  Activity,
  AlertTriangle,
  Briefcase,
  CalendarClock,
  RefreshCw,
  TrendingUp,
  Wallet,
} from 'lucide-react'

export function DashboardPage({ onNavigate }: { onNavigate: (tab: string, ticker?: string) => void }) {
  const qc = useQueryClient()
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: api.getDashboardSummary,
  })

  const syncAll = useMutation({
    mutationFn: () => api.syncAllAssets('auto', '2y'),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
      qc.invalidateQueries({ queryKey: ['assets'] })
      qc.invalidateQueries({ queryKey: ['portfolio'] })
    },
  })

  if (isLoading) {
    return <div className="p-8 text-sm text-slate-400">Carregando visão geral do terminal...</div>
  }

  if (error || !data) {
    return (
      <NoticeBanner
        tone="warning"
        title="Não foi possível carregar o resumo do backend"
        messages={[
          (error as Error)?.message ?? 'Verifique se o servidor FastAPI está rodando em http://localhost:8000.',
        ]}
      />
    )
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">
            Dashboard Executivo · B3
          </h1>
          <p className="text-xs text-slate-400">
            Monitoramento de posições cobertas, prêmios, vencimentos e alertas de risco.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <DataQualityBadge quality={data.meta.quality} source={data.meta.source} />
          <Button
            variant="secondary"
            onClick={() => syncAll.mutate()}
            disabled={syncAll.isPending}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncAll.isPending ? 'animate-spin' : ''}`} />
            {syncAll.isPending ? 'Sincronizando...' : 'Sincronizar (Brapi + Yahoo)'}
          </Button>
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <KpiCard
          label="Patrimônio Monitorado"
          value={data.total_monitored_equity !== null ? fmtBRL(data.total_monitored_equity) : '—'}
          sub={`Custo base: ${fmtBRL(data.total_cost_basis)}`}
          icon={<Wallet className="h-4 w-4" />}
        />
        <KpiCard
          label="Ativos Cadastrados"
          value={`${data.registered_assets}`}
          sub={`${data.assets_with_live_data} c/ cotação · ${data.assets_with_options} c/ opções`}
          tone="sky"
          icon={<Briefcase className="h-4 w-4" />}
        />
        <KpiCard
          label="Prêmios no Mês"
          value={fmtBRL(data.premiums_this_month)}
          sub="Líquido de custos registrados"
          tone="emerald"
          icon={<TrendingUp className="h-4 w-4" />}
        />
        <KpiCard
          label="Retorno Médio (Prêmios)"
          value={data.avg_premium_yield_pct !== null ? fmtPct(data.avg_premium_yield_pct) : '—'}
          sub="Sobre preço de referência"
          tone="emerald"
          icon={<Activity className="h-4 w-4" />}
        />
        <KpiCard
          label="Operações Abertas"
          value={`${data.open_trades_count}`}
          sub={`${data.upcoming_expirations.length} vencem em até 60d`}
          tone={data.open_trades_count > 0 ? 'amber' : 'default'}
          icon={<CalendarClock className="h-4 w-4" />}
        />
      </div>

      {/* Alerts + Upcoming expirations */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-amber-400" />
              Alertas e Monitoramento
            </CardTitle>
            <CardDescription>Proximidade do strike, ex-dividendo e qualidade dos dados</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.alerts.length === 0 ? (
              <p className="text-xs text-slate-400">Nenhum alerta crítico ativo no momento.</p>
            ) : (
              data.alerts.map((al, i) => (
                <div
                  key={i}
                  className={`rounded-md border p-2.5 text-xs ${
                    al.severity === 'DANGER'
                      ? 'border-rose-500/40 bg-rose-500/10 text-rose-200'
                      : al.severity === 'WARNING'
                        ? 'border-amber-500/40 bg-amber-500/10 text-amber-200'
                        : 'border-slate-700 bg-slate-800/60 text-slate-300'
                  }`}
                >
                  <div className="mb-1 flex items-center justify-between">
                    <span className="font-mono font-semibold">{al.ticker}</span>
                    <Badge
                      variant={
                        al.severity === 'DANGER'
                          ? 'rose'
                          : al.severity === 'WARNING'
                            ? 'amber'
                            : 'sky'
                      }
                    >
                      {al.category}
                    </Badge>
                  </div>
                  <p className="leading-relaxed">{al.message}</p>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <div className="flex items-center justify-between">
              <div>
                <CardTitle>Próximos Vencimentos (Operações Abertas)</CardTitle>
                <CardDescription>
                  Controle analítico de CALLs vendidas — sem execução automática em corretora
                </CardDescription>
              </div>
              <Button variant="outline" size="sm" onClick={() => onNavigate('portfolio')}>
                Gerenciar Carteira
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {data.upcoming_expirations.length === 0 ? (
              <div className="rounded-md border border-dashed border-slate-700 p-6 text-center text-xs text-slate-400">
                Nenhuma operação de Covered Call aberta registrada.{' '}
                <button
                  className="text-emerald-400 underline hover:text-emerald-300"
                  onClick={() => onNavigate('simulator', 'PETR4')}
                >
                  Simular PETR4 agora
                </button>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Opção</th>
                      <th className="py-2 pr-3">Ativo</th>
                      <th className="py-2 pr-3 text-right">Strike</th>
                      <th className="py-2 pr-3 text-right">Spot</th>
                      <th className="py-2 pr-3 text-right">Distância</th>
                      <th className="py-2 pr-3 text-right">Prêmio Líq.</th>
                      <th className="py-2 text-right">Vencimento</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {data.upcoming_expirations.map((t) => (
                      <tr key={t.id} className="hover:bg-slate-800/40">
                        <td className="num py-2 pr-3 font-semibold text-slate-100">{t.option_symbol}</td>
                        <td className="py-2 pr-3">{t.underlying}</td>
                        <td className="num py-2 pr-3 text-right">{fmtBRL(t.strike)}</td>
                        <td className="num py-2 pr-3 text-right">{fmtBRL(t.current_spot)}</td>
                        <td
                          className={`num py-2 pr-3 text-right font-medium ${
                            t.distance_to_strike_pct === null
                              ? 'text-slate-400'
                              : t.distance_to_strike_pct <= 0
                                ? 'text-rose-400'
                                : t.distance_to_strike_pct <= 3
                                  ? 'text-amber-400'
                                  : 'text-emerald-400'
                          }`}
                        >
                          {t.distance_to_strike_pct !== null ? fmtPct(t.distance_to_strike_pct) : '—'}
                        </td>
                        <td className="num py-2 pr-3 text-right text-emerald-400">
                          {fmtBRL(t.net_premium)}
                        </td>
                        <td className="num py-2 text-right text-slate-300">{fmtDate(t.expiration_date)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Sync Audit Log */}
      <Card>
        <CardHeader>
          <CardTitle>Histórico Recente de Sincronizações e Importações</CardTitle>
          <CardDescription>Rastreabilidade das fontes de dados carregadas no SQLite local</CardDescription>
        </CardHeader>
        <CardContent>
          {data.recent_syncs.length === 0 ? (
            <p className="text-xs text-slate-400">
              Nenhuma importação ou sincronização executada ainda. Use o botão{' '}
              <strong>Sincronizar brapi.dev</strong> acima ou importe arquivos B3 COTAHIST / CSV na aba{' '}
              <strong>Analisador de Opções</strong>.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Fonte</th>
                    <th className="py-2 pr-3">Alvo</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3 text-right">Registros</th>
                    <th className="py-2">Observações</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {data.recent_syncs.map((s) => (
                    <tr key={s.id}>
                      <td className="num py-2 pr-3 text-slate-200">{s.source}</td>
                      <td className="num py-2 pr-3 text-slate-300">{s.target}</td>
                      <td className="py-2 pr-3">
                        <Badge
                          variant={
                            s.status === 'SUCCESS'
                              ? 'emerald'
                              : s.status === 'PARTIAL'
                                ? 'amber'
                                : 'rose'
                          }
                        >
                          {s.status}
                        </Badge>
                      </td>
                      <td className="num py-2 pr-3 text-right">{s.records_affected}</td>
                      <td className="max-w-md truncate py-2 text-slate-400">{s.message}</td>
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
