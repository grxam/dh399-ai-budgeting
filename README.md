# AI Finance & Budgeting Assistant (DH399)
>[!NOTE]
**Disclaimer:** This project was developed as a term project for DH399 (AI Agents at Work and in Society) at Wilfrid Laurier University. The concept, system design, local hardware setup, and model selection and configuration (Qwen3.5 9B) were my own work. Code was written with assistance from Claude Opus (Anthropic) and Gemma 4 12B QAT (run locally). The main goal was to learn how to use local hardware and open-weight LLMs to build agentic AI workflows. It is intended for educational purposes only.

[![CI](https://github.com/grxam/dh399-ai-budgeting/actions/workflows/ci.yml/badge.svg)](https://github.com/grxam/dh399-ai-budgeting/actions/workflows/ci.yml)

A budgeting app built from two cooperating AI agents, a database, a JSON API and a mobile-first web app called **stashflow**:

1. **Vision agent** – reads a photo or screenshot of a receipt and extracts structured data (merchant, date, line items, totals, category).
2. **Database** – stores receipts and line items, manual expenses and income, monthly budgets, savings goals and goal top-ups (SQLite).
3. **Reasoning agent** – reads the stored data and gives budgeting advice: a full report, a short tip for the Insights screen, or answers in the Ask chat.
4. **API + web app** – a FastAPI server and a React + Vite frontend (Overview, Budgets, Receipt, Insights, Goals, Activity, Ask).

```
 receipt image ──▶ Vision Agent ──▶ validated Receipt ──▶ Database ──▶ Reasoning Agent ──▶ advice
                                                             ▲
                                         web app ──▶ API ────┘
```

See [docs/architecture.md](docs/architecture.md) for details and [web/README.md](web/README.md) for the web app.

## Quick start

Requires Python 3.11+ and a local model server such as [Ollama](https://ollama.com) or LM Studio running Qwen 3.5-9B. No cloud API key is needed.

```powershell
git clone https://github.com/grxam/dh399-ai-budgeting.git
cd dh399-ai-budgeting
python -m venv .venv
.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
copy .env.example .env              # then set the model server URL and model names

```

Try it:

```powershell
budget-ai ingest data\samples\receipt.jpg   # vision agent -> database
budget-ai summary                           # spending by category
budget-ai advise "Where can I cut spending this month?"
budget-ai budget set groceries 500          # monthly budget (also: budget list / delete)
budget-ai goal add "Emergency fund" 2000 --date 2027-06-30   # also: goal list / contribute / delete
budget-ai seed-demo                         # demo data in data\demo.db (never touches DATABASE_PATH)
```

Run the checks:

```powershell
pytest
```

## Repository layout

| Path | Purpose |
|------|---------|
| `src/budget_ai/vision/` | Vision agent (image → structured receipt) |
| `src/budget_ai/reasoning/` | Reasoning agent (data → advice, tips and chat answers) |
| `src/budget_ai/db/` | Database schema and queries |
| `src/budget_ai/models.py` | Shared Pydantic schemas and category lists – the contract between components |
| `src/budget_ai/budgets.py` | Budget and goal progress for a month |
| `src/budget_ai/insights.py` | Spending insights, period breakdowns and notifications |
| `src/budget_ai/demo.py` | Demo data for presentations (`budget-ai seed-demo`) |
| `src/budget_ai/api/` | FastAPI JSON API (`budget-ai-api`) |
| `src/budget_ai/cli.py` | `budget-ai` command line |
| `web/` | stashflow web app (React + Vite), see [web/README.md](web/README.md) |
| `tests/` | Unit tests (no network calls; agents are mocked) |
| `data/samples/` | Sample receipts (**synthetic only**, see data policy) |
| `docs/` | Architecture notes |
| `.github/` | CI (runs the tests and builds the web app) |

## Data & privacy

Never commit real receipts, API keys, or databases. Use synthetic or redacted samples.

> The reasoning agent gives general budgeting suggestions, not licensed financial advice.

## API

To start the API server, install the API dependencies and run it:

```powershell
pip install -e ".[dev,api]"
budget-ai-api                     # uses DATABASE_PATH from .env
budget-ai-api --db data/demo.db   # or any other database file
```

It listens on `http://127.0.0.1:8000` (set `API_PORT` to change it). Interactive documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). To use the web app on top of it, see [web/README.md](web/README.md).

## License

[MIT](LICENSE)
