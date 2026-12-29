import type {
  AssetHistoryResponse,
  AssetSummary,
  BacktestResponse,
  CoveredCallResponse,
  CoveredCallTrade,
  DashboardSummary,
  MonteCarloResponse,
  OptionsChainResponse,
  PortfolioResponse,
  ProbabilityResponse,
  RankingResponse,
  StrikesSimulationResponse,
} from '@/types/api'

// Em produção (Render Static Site), defina VITE_API_BASE_URL com a URL pública do
// backend (ex.: https://covered-call-api.onrender.com). Localmente usa o proxy do Vite.
const API_BASE = import.meta.env.VITE_API_BASE_URL ?? '/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers ?? {}),
    },
  })
  if (!res.ok) {
    let detail = `Erro HTTP ${res.status}`
    try {
      const json = await res.json()
      if (json?.detail) detail = typeof json.detail === 'string' ? json.detail : JSON.stringify(json.detail)
    } catch {
      // ignore parse failure
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export const api = {
  getDashboardSummary: () => request<DashboardSummary>('/dashboard/summary'),
  getAssets: () => request<AssetSummary[]>('/assets'),
  upsertAsset: (payload: { ticker: string; name?: string; sector?: string; current_price?: number | null }) =>
    request<AssetSummary>('/assets', { method: 'POST', body: JSON.stringify(payload) }),
  getAssetHistory: (ticker: string, limit = 520) =>
    request<AssetHistoryResponse>(`/assets/${encodeURIComponent(ticker)}/history?limit=${limit}`),
  syncAsset: (ticker: string, range = '2y', provider: 'auto' | 'brapi' | 'yahoo' = 'auto') =>
    request<Record<string, unknown>>(
      `/assets/${encodeURIComponent(ticker)}/sync?range_period=${range}&provider=${provider}`,
      { method: 'POST' },
    ),
  syncAllAssets: (provider: 'auto' | 'brapi' | 'yahoo' = 'auto', range = '2y') =>
    request<Record<string, unknown>>(`/imports/sync-all?provider=${provider}&range_period=${range}`, {
      method: 'POST',
    }),

  getOptionsChain: (
    ticker: string,
    params?: {
      expiration_date?: string
      option_type?: string
      min_otm_pct?: number
      max_otm_pct?: number
      min_volume?: number
      include_expired?: boolean
    },
  ) => {
    const qs = new URLSearchParams()
    if (params?.expiration_date) qs.set('expiration_date', params.expiration_date)
    if (params?.option_type) qs.set('option_type', params.option_type)
    if (params?.min_otm_pct !== undefined) qs.set('min_otm_pct', String(params.min_otm_pct))
    if (params?.max_otm_pct !== undefined) qs.set('max_otm_pct', String(params.max_otm_pct))
    if (params?.min_volume !== undefined) qs.set('min_volume', String(params.min_volume))
    if (params?.include_expired) qs.set('include_expired', 'true')
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<OptionsChainResponse>(`/options/${encodeURIComponent(ticker)}/chain${suffix}`)
  },

  addManualOption: (payload: Record<string, unknown>) =>
    request<Record<string, unknown>>('/options/manual', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runProbability: (payload: Record<string, unknown>) =>
    request<ProbabilityResponse>('/simulation/probability', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runMonteCarlo: (payload: Record<string, unknown>) =>
    request<MonteCarloResponse>('/simulation/monte-carlo', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runCoveredCall: (payload: Record<string, unknown>) =>
    request<CoveredCallResponse>('/simulation/covered-call', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runStrikes: (payload: Record<string, unknown>) =>
    request<StrikesSimulationResponse>('/simulation/strikes', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runBacktest: (payload: Record<string, unknown>) =>
    request<BacktestResponse>('/backtesting/run', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getPortfolio: () => request<PortfolioResponse>('/portfolio'),
  upsertPortfolio: (payload: Record<string, unknown>) =>
    request<PortfolioResponse>('/portfolio', { method: 'POST', body: JSON.stringify(payload) }),
  deletePortfolio: (ticker: string) =>
    request<Record<string, unknown>>(`/portfolio/${encodeURIComponent(ticker)}`, { method: 'DELETE' }),

  getTrades: () => request<CoveredCallTrade[]>('/portfolio/trades'),
  createTrade: (payload: Record<string, unknown>) =>
    request<CoveredCallTrade>('/portfolio/trades', { method: 'POST', body: JSON.stringify(payload) }),
  updateTrade: (id: number, payload: Record<string, unknown>) =>
    request<CoveredCallTrade>(`/portfolio/trades/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  getRanking: (params: Record<string, string | number | boolean>) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => qs.set(k, String(v)))
    return request<RankingResponse>(`/opportunities/ranking?${qs.toString()}`)
  },

  postRankingCustom: (
    weights: Record<string, number>,
    params: Record<string, string | number | boolean>,
  ) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => qs.set(k, String(v)))
    return request<RankingResponse>(`/opportunities/ranking?${qs.toString()}`, {
      method: 'POST',
      body: JSON.stringify(weights),
    })
  },

  uploadCotahist: (file: File, tickers?: string) => {
    const fd = new FormData()
    fd.append('file', file)
    if (tickers) fd.append('tickers', tickers)
    return request<Record<string, unknown>>('/imports/cotahist', { method: 'POST', body: fd })
  },

  uploadCsv: (kind: 'prices' | 'options' | 'dividends', ticker: string, file: File) => {
    const fd = new FormData()
    fd.append('ticker', ticker)
    fd.append('file', file)
    return request<Record<string, unknown>>(`/imports/csv/${kind}`, { method: 'POST', body: fd })
  },
}
