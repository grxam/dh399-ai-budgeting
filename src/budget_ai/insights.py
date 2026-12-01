"""Spending insights and notifications for the web app.

Both are worked out from the database on request; nothing extra is stored.
"""
from calendar import monthrange
from datetime import date, timedelta
from typing import Any

from budget_ai.budgets import budget_report, current_month
from budget_ai.db.database import Database


def month_bounds(month: str) -> tuple[date, date]:
    """First and last day of a YYYY-MM month."""
    year, mon = (int(part) for part in month.split("-"))
    return date(year, mon, 1), date(year, mon, monthrange(year, mon)[1])


def previous_month(month: str) -> str:
    first, _ = month_bounds(month)
    return (first - timedelta(days=1)).strftime("%Y-%m")


def spending_insights(
    db: Database, month: str | None = None, today: date | None = None
) -> dict[str, Any]:
    """Spending for a month compared with the same days of the month before.

    For the current month the period runs from the 1st to today; for a past
    month it is the whole month. The comparison uses the same number of days
    from the start of the previous month (cut short if that month is shorter).
    """
    today = today or date.today()
    month = month or current_month(today)
    first, last = month_bounds(month)
    end = today if first <= today <= last else last
    days = (end - first).days + 1

    prev_first, prev_last = month_bounds(previous_month(month))
    prev_end = min(prev_first + timedelta(days=days - 1), prev_last)

    spent = db.spending_between(first, end)
    prev_spent = db.spending_between(prev_first, prev_end)
    change_pct = round((spent - prev_spent) / prev_spent * 100, 1) if prev_spent > 0 else None

    week_start = end - timedelta(days=6)
    per_day = db.daily_spending(week_start, end)
    daily = []
    for offset in range(7):
        day = week_start + timedelta(days=offset)
        daily.append({"date": day.isoformat(), "amount": per_day.get(day.isoformat(), 0.0)})

    # Every day of the period, so the app can chart the whole month.
    month_per_day = db.daily_spending(first, end)
    days_in_period = [
        {"date": d.isoformat(), "amount": month_per_day.get(d.isoformat(), 0.0)}
        for d in (first + timedelta(days=i) for i in range(days))
    ]

    by_category = sorted(
        db.spending_by_category_for_month(month).items(), key=lambda kv: kv[1], reverse=True
    )

    return {
        "month": month,
        "period": {"start": first.isoformat(), "end": end.isoformat()},
        "spent": spent,
        "previous": {
            "start": prev_first.isoformat(),
            "end": prev_end.isoformat(),
            "spent": prev_spent,
        },
        "change_pct": change_pct,
        "difference": round(prev_spent - spent, 2),
        "daily": daily,
        "days": days_in_period,
        "last_7_days_total": round(sum(d["amount"] for d in daily), 2),
        "by_category": [{"category": c, "amount": a} for c, a in by_category],
    }


def _months_between(start: date, end: date) -> list[str]:
    """Every YYYY-MM from start's month to end's month, in order."""
    months, year, mon = [], start.year, start.month
    while (year, mon) <= (end.year, end.month):
        months.append(f"{year:04d}-{mon:02d}")
        year, mon = (year + 1, 1) if mon == 12 else (year, mon + 1)
    return months


def _totals(rows: list[dict], kind: str) -> float:
    return round(sum(r["amount"] for r in rows if r["kind"] == kind), 2)


def _by_category(rows: list[dict], kind: str, months: int) -> list[dict[str, Any]]:
    """Per-category totals for one kind, biggest first, with share and monthly average."""
    totals: dict[str, dict[str, float]] = {}
    for r in rows:
        if r["kind"] == kind:
            entry = totals.setdefault(r["category"], {"amount": 0.0, "count": 0})
            entry["amount"] += r["amount"]
            entry["count"] += r["count"]
    grand = sum(e["amount"] for e in totals.values()) or 1.0
    result = [
        {
            "category": category,
            "amount": round(e["amount"], 2),
            "count": int(e["count"]),
            "pct": round(e["amount"] / grand * 100, 1),
            "monthly_average": round(e["amount"] / months, 2),
        }
        for category, e in totals.items()
    ]
    return sorted(result, key=lambda c: c["amount"], reverse=True)


def period_breakdown(
    db: Database,
    start: date,
    end: date,
    categories: list[str] | None = None,
) -> dict[str, Any]:
    """Spending and income from start to end (inclusive), by month and by category.

    categories, if given, keeps only those categories (expense or income) in
    every figure. The comparison is the same number of days just before start.
    """
    if start > end:
        raise ValueError("Start date must be on or before the end date")

    def flows(s: date, e: date) -> list[dict]:
        rows = db.money_flows(s, e)
        return [r for r in rows if r["category"] in categories] if categories else rows

    rows = flows(start, end)
    months = _months_between(start, end)

    per_month = {m: {"month": m, "spent": 0.0, "income": 0.0, "saved": 0.0} for m in months}
    field = {"expense": "spent", "income": "income", "savings": "saved"}
    for r in rows:
        if r["month"] in per_month:
            per_month[r["month"]][field[r["kind"]]] += r["amount"]
    for m in per_month.values():
        for key in ("spent", "income", "saved"):
            m[key] = round(m[key], 2)

    days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days - 1)
    prev_rows = flows(prev_start, prev_end)

    spent, income = _totals(rows, "expense"), _totals(rows, "income")
    prev_spent = _totals(prev_rows, "expense")
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat(), "days": days, "months": len(months)},
        "categories": categories or [],
        "spent": spent,
        "income": income,
        "net": round(income - spent, 2),
        "saved_to_goals": _totals(rows, "savings"),
        "monthly_average_spent": round(spent / len(months), 2),
        "previous": {
            "start": prev_start.isoformat(),
            "end": prev_end.isoformat(),
            "spent": prev_spent,
            "income": _totals(prev_rows, "income"),
        },
        "change_pct": round((spent - prev_spent) / prev_spent * 100, 1) if prev_spent > 0 else None,
        "months": list(per_month.values()),
        "spending_by_category": _by_category(rows, "expense", len(months)),
        "income_by_category": _by_category(rows, "income", len(months)),
    }


def notifications(
    db: Database, month: str | None = None, today: date | None = None
) -> list[dict[str, Any]]:
    """Alerts about budgets and goals, most urgent first.

    Each has a stable "id" (so the app can remember which were read), a
    "kind" and the numbers needed to word it. The app writes the text, so
    category names can be shown with friendly labels.
    """
    today = today or date.today()
    report = budget_report(db, month=month, today=today)
    month = report["month"]
    items: list[dict[str, Any]] = []

    for b in report["budgets"]:
        if b["state"] in ("over", "warning"):
            kind = "budget_over" if b["state"] == "over" else "budget_warning"
            items.append({
                "id": f"{kind}:{b['category']}:{month}",
                "kind": kind,
                "category": b["category"],
                "spent": b["spent"],
                "limit": b["monthly_limit"],
                "pct_used": b["pct_used"],
            })

    for g in report["goals"]:
        if g["state"] in ("done", "overdue"):
            kind = "goal_done" if g["state"] == "done" else "goal_overdue"
            items.append({
                "id": f"{kind}:{g['id']}",
                "kind": kind,
                "goal_id": g["id"],
                "name": g["name"],
                "saved": g["saved_amount"],
                "target": g["target_amount"],
            })

    order = {"budget_over": 0, "goal_overdue": 1, "budget_warning": 2, "goal_done": 3}
    items.sort(key=lambda n: order[n["kind"]])
    return items
