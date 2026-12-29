import { useState } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  Award,
  BarChart3,
  Briefcase,
  Calculator,
  History,
  LayoutDashboard,
  ShieldCheck,
} from 'lucide-react'
import { DashboardPage } from '@/pages/DashboardPage'
import { OptionsAnalyzerPage } from '@/pages/OptionsAnalyzerPage'
import { SimulatorPage } from '@/pages/SimulatorPage'
import { BacktestingPage } from '@/pages/BacktestingPage'
import { PortfolioPage } from '@/pages/PortfolioPage'
import { RankingPage } from '@/pages/RankingPage'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
})

const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'analyzer', label: 'Analisador de Opções', icon: BarChart3 },
  { id: 'simulator', label: 'Simulador & Strikes', icon: Calculator },
  { id: 'backtesting', label: 'Backtesting', icon: History },
  { id: 'portfolio', label: 'Carteira', icon: Briefcase },
  { id: 'ranking', label: 'Ranking', icon: Award },
]

function TerminalShell() {
  const [activeTab, setActiveTab] = useState('dashboard')
  const [selectedTicker, setSelectedTicker] = useState('PETR4')

  const handleNavigate = (tab: string, ticker?: string) => {
    if (ticker) setSelectedTicker(ticker)
    setActiveTab(tab)
  }

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Sidebar */}
      <aside className="sticky top-0 flex h-screen w-60 shrink-0 flex-col border-r border-slate-800/90 bg-slate-950/95">
        <div className="border-b border-slate-800/90 p-4">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/30">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-100">
                Covered Call Analyzer
              </div>
              <div className="font-mono text-[10px] uppercase tracking-wider text-emerald-400/90">
                B3 Quant Terminal
              </div>
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-2.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            const active = activeTab === item.id
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-xs font-medium transition-colors ${
                  active
                    ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30'
                    : 'text-slate-400 hover:bg-slate-900 hover:text-slate-100'
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </button>
            )
          })}
        </nav>

        <div className="border-t border-slate-800/90 p-3 text-[10px] leading-relaxed text-slate-500">
          <div className="mb-1 font-semibold uppercase tracking-wider text-slate-400">
            Somente Análise
          </div>
          Esta ferramenta não executa ordens na corretora e não constitui recomendação de investimento.
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-x-hidden p-5 lg:p-6">
        <div className="mx-auto max-w-[1440px]">
          {activeTab === 'dashboard' && <DashboardPage onNavigate={handleNavigate} />}
          {activeTab === 'analyzer' && (
            <OptionsAnalyzerPage
              selectedTicker={selectedTicker}
              onSelectTicker={setSelectedTicker}
            />
          )}
          {activeTab === 'simulator' && (
            <SimulatorPage
              selectedTicker={selectedTicker}
              onSelectTicker={setSelectedTicker}
            />
          )}
          {activeTab === 'backtesting' && (
            <BacktestingPage
              selectedTicker={selectedTicker}
              onSelectTicker={setSelectedTicker}
            />
          )}
          {activeTab === 'portfolio' && (
            <PortfolioPage onOpenAnalyzer={(t) => handleNavigate('analyzer', t)} />
          )}
          {activeTab === 'ranking' && <RankingPage />}
        </div>
      </main>
    </div>
  )
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <TerminalShell />
    </QueryClientProvider>
  )
}
export default App
