# Deploy no Render (monorepo)

Este documento descreve como implantar o monorepo no [Render](https://render.com),
usando o Blueprint em `render.yaml` (na raiz do repositório) ou criando os serviços
manualmente no Dashboard.

## Serviços

| Serviço | Tipo | Root Directory | Build Command | Start Command / Publish |
|---|---|---|---|---|
| `covered-call-api` | Web Service (Python) | `venda_opcoes_backEnd` | `pip install -r requirements.txt` | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| `covered-call-ui` | Static Site | `venda_opcoes_frontEnd` | `yarn install --frozen-lockfile && yarn build` | Publish directory: `dist` |

## Como implantar via Blueprint

1. Envie o repositório para o GitHub/GitLab.
2. No Render: **New → Blueprint** e selecione o repositório.
3. O Render lê `render.yaml` e cria os dois serviços.

## Variáveis de ambiente

Configure no Dashboard (Render → serviço → Environment) os valores marcados
com `sync: false` no Blueprint:

| Variável | Serviço | Descrição |
|---|---|---|
| `BRAPI_TOKEN` | backend | Token opcional da brapi.dev (libera todos os tickers B3 e mais requisições). |
| `CORS_ORIGINS` | backend | Origem permitida para CORS — use a URL do frontend (ex.: `https://covered-call-ui.onrender.com`). Pode ser lista separada por vírgula. |
| `VITE_API_BASE_URL` | frontend | URL base da API no build (ex.: `https://covered-call-api.onrender.com`). Sem ela, o frontend usa `/api` (relativo), que só funciona localmente com o proxy do Vite. |

A versão do Python é fixada em `3.12.10` (via `PYTHON_VERSION` no Blueprint e
`.python-version` em `venda_opcoes_backEnd/`).

## Banco de dados (SQLite)

Por padrão, o backend grava em `../data/market.db` (efêmero no filesystem do
Render — **os dados são perdidos a cada redeploy**). Para persistência:

1. Anexe um **Persistent Disk** ao serviço `covered-call-api` (requer plano pago),
   por exemplo com `mountPath: /var/data`.
2. Defina a variável `DATABASE_PATH=/var/data/market.db`.

Exemplo de bloco de disco no `render.yaml` (comente/descomente conforme o plano):

```yaml
disk:
  name: sqlite-data
  mountPath: /var/data
  sizeGB: 1
```

## Como o frontend encontra a API

- **Local (dev):** `vite.config.ts` faz proxy de `/api` para `http://localhost:8000`.
- **Produção (Render):** `src/services/api.ts` usa
  `import.meta.env.VITE_API_BASE_URL ?? '/api'`. Defina `VITE_API_BASE_URL` como a
  URL pública do backend para o build apontar para ele.

## Execução local

Veja a seção "Como Executar no Windows" no `README.md`. Resumo:

```powershell
# Backend (uma única vez)
cd venda_opcoes_backEnd
py -3.12 -m venv .venv     # ou: python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Frontend (uma única vez)
cd ..\venda_opcoes_frontEnd
yarn install               # ou: npm install

# Iniciar ambos
cd ..
.\start-all.ps1
```
