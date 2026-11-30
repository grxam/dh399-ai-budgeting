# AI Finance & Budgeting Assistant (DH399)
>[!NOTE]
**Disclaimer:** This project was developed as a term project for DH399 (AI Agents at Work and in Society) at Wilfrid Laurier University. The concept, system design, local hardware setup, and model selection and configuration (Qwen3.5 9B) were my own work. Code was written with assistance from Claude Opus (Anthropic) and Gemma 4 12B QAT (run locally). The main goal was to learn how to use local hardware and open-weight LLMs to build agentic AI workflows. It is intended for educational purposes only.

[![CI](https://github.com/grxam/dh399-ai-budgeting/actions/workflows/ci.yml/badge.svg)](https://github.com/grxam/dh399-ai-budgeting/actions/workflows/ci.yml)

A budgeting app built from two cooperating AI agents and a database:

1. **Vision agent** – reads a photo or screenshot of a receipt and extracts structured data (merchant, date, line items, totals, category).
2. **Database** – stores the extracted receipts and line items (SQLite by default).
3. **Reasoning agent** – reads the stored data and gives budgeting advice (spending patterns, overspending, savings suggestions).

```
 receipt image ──▶ Vision Agent ──▶ validated Receipt ──▶ Database ──▶ Reasoning Agent ──▶ advice
```

See [docs/architecture.md](docs/architecture.md) for details.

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
```

Run the checks:

```powershell
pytest
```

## Planned repository layout (code is being written)

| Path | Purpose |
|------|---------|
| `src/budget_ai/vision/` | Vision agent (image → structured receipt) |
| `src/budget_ai/reasoning/` | Reasoning agent (data → advice) |
| `src/budget_ai/db/` | Database schema and queries |
| `src/budget_ai/models.py` | Shared Pydantic schemas – the contract between agents |
| `src/budget_ai/pipeline.py` | Wires the pieces together |
| `src/budget_ai/cli.py` | `budget-ai` command line |
| `tests/` | Unit tests (no network calls; agents are mocked) |
| `data/samples/` | Sample receipts (**synthetic only**, see data policy) |
| `docs/` | Architecture notes |
| `.github/` | CI (runs the tests) |

## Data & privacy

Never commit real receipts, API keys, or databases. Use synthetic or redacted samples.

> The reasoning agent gives general budgeting suggestions, not licensed financial advice.

## API

To start the API server, first install the API dependencies and then run the command:
```powershell
pip install -e ".[api]"
budget-ai-api
```
Interactive documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

## License

[MIT](LICENSE)
