# Covered Call Analyzer — Plataforma Quantitativa de Opções (B3)

Ferramenta local de **análise e apoio à decisão** para estratégias de venda coberta de opções CALL (*Covered Calls*) no mercado brasileiro (B3), com foco em **preservação das ações em carteira**.

> **Aviso:** Esta aplicação **NÃO executa ordens** na corretora, **NÃO inventa cotações, prêmios ou volatilidades** e não constitui recomendação de investimento.

---

## 1. Estrutura do Projeto

```text
venda_opcoes/
├── venda_opcoes_backEnd/        # Backend Python 3.12+ / FastAPI / Motor Quantitativo
│   ├── app/
│   │   ├── api/routes/          # REST API (assets, options, simulation, backtesting, portfolio, opportunities, imports)
│   │   ├── core/                # Config (.env), SQLAlchemy SQLite, logging
│   │   ├── models/              # ORM (Asset, PriceHistory, CorporateEvent, OptionContract, OptionQuoteHistory, ...)
│   │   ├── providers/           # Arquitetura intercambiável (brapi.dev, parser COTAHIST B3, CSV importer)
│   │   ├── schemas/             # Pydantic v2 + enums de qualidade de dados
│   │   ├── services/            # Volatilidade, Black-Scholes-Merton, Monte Carlo, Probabilidades, Covered Call, Backtesting, Ranking
│   │   └── main.py
│   ├── tests/                   # 23 testes unitários e de integração (pytest)
│   ├── .env.example
│   └── requirements.txt
├── venda_opcoes_frontEnd/       # Frontend React + TypeScript + Vite + Tailwind + Recharts + React Query + RHF
│   └── src/
│       ├── components/          # UI dark terminal & badges de qualidade de dados
│       ├── pages/               # Dashboard, Analisador, Simulador, Backtesting, Carteira, Ranking
│       ├── services/            # Cliente REST tipado
│       ├── types/
│       └── utils/
├── data/
│   └── market.db                # Banco SQLite criado automaticamente na inicialização
├── start-backend.ps1
├── start-frontend.ps1
├── start-all.ps1
└── README.md
```

---

## 2. Como Executar no Windows

### Pré-requisitos
- Python 3.12+
- Node.js 20+ (inclui `npm`)

### Configuração inicial

1. **Backend (opcional: configurar token da brapi.dev)**
   ```powershell
   Copy-Item venda_opcoes_backEnd\.env.example venda_opcoes_backEnd\.env
   ```
   Edite `BRAPI_TOKEN=` caso possua uma chave da [brapi.dev](https://brapi.dev). Sem token, a API gratuita normalmente libera apenas alguns ativos de exemplo (como `PETR4`).

2. **Instalar dependências (se necessário)**
   ```powershell
   cd venda_opcoes_backEnd
   py -3.12 -m venv .venv        # ou: python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt

   cd ..\venda_opcoes_frontEnd
   yarn install                  # ou: npm install
   ```

3. **Iniciar ambos os servidores**
   ```powershell
   .\start-all.ps1
   ```
   Ou separadamente:
   - Backend: `.\start-backend.ps1` → http://localhost:8000 | Swagger: http://localhost:8000/docs
   - Frontend: `.\start-frontend.ps1` → http://localhost:5173

   > Os scripts **não instalam** Python, Node, Yarn nem dependências automaticamente.
   > Eles detectam o interpretador Python (` .venv` → `py -3.12` → `py -3` → `python`)
   > e verificam `node_modules\.bin\vite.cmd`; se algo faltar, exibem os comandos
   > manuais de instalação.

4. **Rodar testes automatizados do motor quantitativo e API**
   ```powershell
   cd venda_opcoes_backEnd
   .\.venv\Scripts\python.exe -m pytest -v
   ```

---

## 3. Camada de Dados B3 (Provedores Intercambiáveis)

| Fonte | Custo | Histórico de Opções | Observações |
|---|---|---|---|
| **brapi.dev** | Freemium | Sim (v2 `/api/v2/options/*`) | JSON limpo. Plano gratuito sem token restringe ativos (ex.: `PETR4`). Com `BRAPI_TOKEN` no `.env` libera demais tickers e mais requisições. |
| **B3 COTAHIST (`.ZIP`/`.TXT`)** | 100% Gratuito | Sim (oficial, décadas) | Arquivo oficial de largura fixa (245 bytes). O parser interno lê `TPMERC=010` (ações), `070` (CALL) e `080` (PUT), incluindo `PREOFC` (bid), `PREOFV` (ask), `PREEXE` (strike), `DATVEN` e `FATCOT`. |
| **CSV (Preços / Opções / Proventos)** | Manual | Depende do usuário | Aceita `,` ou `;`, decimais em vírgula BR ou ponto US, cabeçalhos em PT ou EN. |
| **Entrada Manual** | Manual | Snapshot | Cadastro rápido pela interface, marcado com qualidade `MANUAL`. |
| **OpLab / Nelogica / Mais Retorno** | Pago / Freemium | Sim | Alternativas profissionais caso queira plugar novos provedores implementando `MarketDataProvider` em `app/providers/base.py`. |

### Indicadores de Qualidade de Dados
Toda resposta da API e tela exibe explicitamente:
- `REAL_TIME` — Dados em tempo real
- `DELAYED` — Dados com atraso (ex.: brapi.dev)
- `HISTORICAL` — Dados históricos / fechamento (ex.: COTAHIST)
- `MANUAL` — Dados informados pelo usuário ou CSV manual
- `UNAVAILABLE` — Dados indisponíveis (nunca preenchidos com valores fictícios)

---

## 4. Metodologias e Fórmulas Matemáticas

### Volatilidade Histórica Anualizada (B3: 252 pregões)
$$r_t = \ln\left(\frac{P_t}{P_{t-1}}\right), \qquad \sigma_{\text{HV},w} = \sqrt{252}\cdot \text{std}_{\text{amostral}}(r_{t-w+1},\dots,r_t)$$
Janelas: **30, 60, 90, 180 e 252 pregões** (mais realizada recente de 10 e 20 dias).

### Black-Scholes-Merton (com dividendos contínuos ou discretos)
Ajuste para dividendos discretos até o vencimento:
$$S_{\text{adj}} = S - \sum D_i e^{-r t_i}$$
$$d_1 = \frac{\ln(S_{\text{adj}}/K) + (r - q + \frac{1}{2}\sigma^2)T}{\sigma\sqrt{T}}, \qquad d_2 = d_1 - \sigma\sqrt{T}$$
$$C = S_{\text{adj}} e^{-qT} N(d_1) - K e^{-rT} N(d_2)$$
Probabilidade neutra ao risco de terminar ITM: $P(S_T > K) = N(d_2)$.  
Volatilidade implícita (IV) extraída pelo método de Brent dentro dos limites de não-arbitragem.

### Probabilidade de Toque (Princípio da Reflexão para GBM)
Com $b = \ln(K/S) > 0$ e deriva logarítmica $m = \mu - \frac{1}{2}\sigma^2$:
$$P\left(\max_{0 \le t \le T} S_t \ge K\right) = N\left(\frac{-b + mT}{\sigma\sqrt{T}}\right) + \exp\left(\frac{2mb}{\sigma^2}\right) N\left(\frac{-b - mT}{\sigma\sqrt{T}}\right)$$

### Monte Carlo (GBM com variáveis antitéticas e Bootstrap Histórico)
- **GBM:** $S_{t+1} = S_t \exp\left((r - q - \frac{1}{2}\sigma^2)\Delta t + \sigma\sqrt{\Delta t}\,Z_t\right)$, com subtração exata de dividendos discretos nas datas-ex.
- **Bootstrap:** Reamostragem com reposição dos retornos logarítmicos históricos reais, preservando caudas pesadas e assimetria observadas.
- Retorna `P(S_T > K)`, `P(S_T <= K)`, `P(max(S_t) >= K)`, média, mediana, P5, P10, P25, P75, P90, P95 e histograma completo.

### Calibração Estatística (Brier Score)
$$\text{Brier} = \frac{1}{N} \sum_{i=1}^{N} (\hat{p}_i - y_i)^2$$
onde $\hat{p}_i$ é a probabilidade prevista na **data de entrada** (sem *look-ahead bias*) e $y_i \in \{0,1\}$ indica se a CALL terminou ITM.

---

## 5. Limitações Conhecidas
- **Calendário de dias úteis:** utiliza `numpy.busday_count` (seg–sex), sem feriados municipais/nacionais brasileiros específicos.
- **Cadeia real de opções B3:** a B3 não oferece API REST gratuita oficial para pessoa física; para histórico realista de backtesting, recomenda-se importar os arquivos anuais **COTAHIST** da B3 ou configurar token na `brapi.dev`.
- **Impostos (IR):** cálculo simplificado com alíquota configurável. Operações de opções no Brasil têm regras próprias de apuração, IRRF e compensação de prejuízos — valide sempre com contador ou nota de corretagem.
- **Exercício antecipado:** avalia opções Americanas próximas de datas ex-dividendo via comparação entre valor extrínseco e provento esperado; não utiliza árvore binomial/finite-differences para prêmio americano completo.

---

## 6. Deploy no Render (produção)

O repositório está preparado para deploy no [Render](https://render.com) via Blueprint
(`render.yaml` na raiz) com dois serviços: backend FastAPI (`venda_opcoes_backEnd`) e
frontend Vite como Static Site (`venda_opcoes_frontEnd`).

- **Build Command (backend):** `pip install -r requirements.txt`
- **Start Command (backend):** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Build Command (frontend):** `yarn install --frozen-lockfile && yarn build`
- **Publish (frontend):** `dist`

Variáveis de ambiente necessárias: `BRAPI_TOKEN`, `CORS_ORIGINS` e `VITE_API_BASE_URL`
(além de `DATABASE_PATH` se usar disco persistente para o SQLite).

Detalhes completos em [`DEPLOY.md`](DEPLOY.md).
