# Architecture

```
                ┌──────────────┐   Receipt (pydantic)   ┌──────────┐
 receipt image ▶│ Vision Agent │──────────────────────▶ │ Database │◀── budgets, goals,
                └──────────────┘                         └────┬─────┘    expenses & income
                                                              │ budget report, insights,
                                                              │ recent activity (JSON)
                                                         ┌────▼────────────┐
                                           question ───▶ │ Reasoning Agent │──▶ advice / tip / chat answer
                                                         └─────────────────┘

 stashflow web app (React + Vite) ──/api──▶ FastAPI ──▶ the pieces above
 budget-ai CLI ─────────────────────────────────────▶ the pieces above
```

Both agents talk to a local, OpenAI-compatible model server (LM Studio or Ollama) at
`OPENAI_BASE_URL`, using `VISION_MODEL` and `REASONING_MODEL` from `.env`. No cloud API is used.

## Components

### Vision agent (`src/budget_ai/vision/`)
Sends the image to a vision-capable model with a strict JSON-only prompt. Output is validated into a `Receipt`; invalid output raises instead of being stored silently. Low confidence or failed checks (`Receipt.review_warnings()`) flag the receipt for review: the CLI asks before saving, and the web app shows an editable form first.

### Database (`src/budget_ai/db/`)
SQLite behind the `Database` class. Tables:

| Table | Holds |
|-------|-------|
| `receipts`, `line_items` | Scanned (or hand-entered) receipts and their items |
| `transactions` | Manual expenses and income (`kind` is `expense` or `income`) |
| `budgets` | Monthly limit per spending category |
| `goals` | Savings goals with target, amount saved, optional date, description and icon |
| `goal_contributions` | Each top-up or withdrawal, so it shows in activity even after the goal is deleted |

New columns are added to older databases on open, so existing files keep working.

### Budgets, insights and notifications (`budgets.py`, `insights.py`)
Worked out from the database on request; nothing extra is stored.
- `budget_report` – spend vs. budget per category for a month (with `over` / `warning` states) and progress toward each goal.
- `spending_insights` – this month so far vs. the same days last month, the last 7 days, and spending by category.
- `period_breakdown` – spending and income over any date range, by month and by category.
- `notifications` – budget and goal alerts, most urgent first.

### Reasoning agent (`src/budget_ai/reasoning/`)
Builds a JSON context from the database and asks the model a question. It has three modes, each with its own prompt:
- **Advise** (`advise`) – a structured report (summary, what I noticed, suggestions) from category totals, recent receipts and the budget report.
- **Brief** (`advise(brief=True)`) – a one- or two-sentence tip, used on the Insights screen.
- **Chat** (`chat`) – conversational answers for the Ask screen, using the month's budget report, insights, income and recent activity, plus the last few messages.

Prompts tell the model to ground every claim in the data and not to give licensed financial advice. Because local models often run with a small (around 4k) context, the context is kept small: only the most recent items, with just the fields the model needs. Reasoning blocks that thinking models emit are stripped from replies.

### API (`src/budget_ai/api/`)
FastAPI app started with `budget-ai-api` (`--db` picks another database file). Endpoints under `/api` cover receipts (extract from an image, save, edit, delete), activity, manual transactions, budgets, goals (contribute, withdraw, undo a top-up), the report, insights, breakdowns, notifications, advice and chat. Full list at `/docs` while it runs.

### Web app (`web/`)
stashflow, a mobile-first React + Vite frontend. The Vite dev server forwards `/api` to the API. See [web/README.md](../web/README.md).

### Shared contract (`src/budget_ai/models.py`)
`Receipt`, `LineItem`, `Transaction`, `Budget` and `Goal`, plus the fixed `CATEGORIES` (spending) and `INCOME_CATEGORIES` lists, are the interface between components, so teammates can work in parallel.

## Design decisions

| Decision | Reason |
|----------|--------|
| Validate model output with Pydantic | LLMs return malformed data; fail loudly |
| SQLite | Zero setup for a team project |
| Local model server, OpenAI-compatible client | No API key or cloud cost; the same code works with LM Studio or Ollama |
| Agents take injected clients | Tests mock the API |
| Fixed category lists | Consistent aggregation for the reasoning agent and the charts |
| Insights computed on request | Nothing to keep in sync when entries are edited or deleted |
| Small context for the reasoning agent | Fits local models' short context windows |
| Demo data in its own file (`data/demo.db`) | Presentations never touch real data |

## Ideas / roadmap

- ~~Budgets and savings goals table; reasoning agent compares spend vs. budget~~
- ~~Human review step when vision `confidence` is low~~
- Duplicate-receipt detection
- ~~Web UI (Streamlit / FastAPI) and image upload~~ (FastAPI + React web app)
- Evaluation set of synthetic receipts with expected JSON to measure vision accuracy
- Reasoning agent tools (SQL queries) instead of a context dump
