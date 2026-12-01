"""Income categories and spending/income breakdowns over custom periods."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from budget_ai.api.app import app
from budget_ai.api.deps import get_db
from budget_ai.db.database import Database
from budget_ai.insights import period_breakdown, spending_insights
from budget_ai.models import Goal, Receipt, Transaction


@pytest.fixture
def db():
    database = Database(":memory:")
    yield database
    database.close()


@pytest.fixture
def client(tmp_path):
    path = str(tmp_path / "api.db")
    app.dependency_overrides[get_db] = lambda: Database(path)
    yield TestClient(app)
    del app.dependency_overrides[get_db]


def seed(db: Database) -> None:
    """Three months of activity: Oct, Nov and Dec 2026, plus one row in Sep."""
    db.save_receipt(Receipt(merchant="Old", total=999, purchase_date=date(2026, 9, 30), category="groceries"))
    db.save_receipt(Receipt(merchant="Market", total=100, purchase_date=date(2026, 10, 5), category="groceries"))
    db.save_receipt(Receipt(merchant="Market", total=50, purchase_date=date(2026, 11, 5), category="groceries"))
    db.add_transaction(Transaction(kind="expense", amount=30, category="dining", txn_date=date(2026, 11, 9)))
    db.add_transaction(Transaction(kind="expense", amount=20, category="dining", txn_date=date(2026, 12, 1)))
    db.add_transaction(Transaction(kind="income", amount=3000, category="salary", txn_date=date(2026, 10, 31)))
    db.add_transaction(Transaction(kind="income", amount=500, category="rental", txn_date=date(2026, 12, 1)))
    goal_id = db.add_goal(Goal(name="Trip", target_amount=1000, saved_amount=300))
    db.contribute_to_goal(goal_id, 40, on=date(2026, 11, 20))
    db.withdraw_from_goal(goal_id, 60, on=date(2026, 12, 1))


# --- income categories -----------------------------------------------------

def test_income_keeps_its_category():
    txn = Transaction(kind="income", amount=500, category="Rental")
    assert txn.category == "rental"


def test_income_without_known_category_is_other_income():
    assert Transaction(kind="income", amount=5).category == "income"
    assert Transaction(kind="income", amount=5, category="groceries").category == "income"


def test_api_saves_income_category_and_filters_by_it(client):
    r = client.post("/api/transactions", json={"kind": "income", "amount": 800, "category": "grant",
                                               "txn_date": "2026-12-01"})
    assert r.status_code == 201
    items = client.get("/api/activity", params={"category": "grant"}).json()["items"]
    assert [(i["kind"], i["category"], i["amount"]) for i in items] == [("income", "grant", 800)]


# --- breakdown ---------------------------------------------------------------

def test_breakdown_totals_and_months(db: Database):
    seed(db)
    b = period_breakdown(db, date(2026, 10, 1), date(2026, 12, 31))

    assert b["spent"] == 200  # 100 + 50 + 30 + 20; September's 999 is outside
    assert b["income"] == 3560  # salary + rental + money taken out of a goal
    assert b["net"] == 3360
    assert b["saved_to_goals"] == 40
    assert b["monthly_average_spent"] == pytest.approx(66.67)
    assert [m["month"] for m in b["months"]] == ["2026-10", "2026-11", "2026-12"]
    assert [m["spent"] for m in b["months"]] == [100, 80, 20]
    assert [m["income"] for m in b["months"]] == [3000, 0, 560]


def test_breakdown_by_category(db: Database):
    seed(db)
    b = period_breakdown(db, date(2026, 10, 1), date(2026, 12, 31))

    spending = {c["category"]: c for c in b["spending_by_category"]}
    assert list(spending) == ["groceries", "dining"]  # biggest first
    assert spending["groceries"]["amount"] == 150
    assert spending["groceries"]["count"] == 2
    assert spending["groceries"]["pct"] == 75.0
    assert spending["groceries"]["monthly_average"] == 50

    income = {c["category"]: c["amount"] for c in b["income_by_category"]}
    assert income == {"salary": 3000, "rental": 500, "savings": 60}


def test_breakdown_category_filter(db: Database):
    seed(db)
    b = period_breakdown(db, date(2026, 10, 1), date(2026, 12, 31), categories=["dining", "salary"])

    assert b["spent"] == 50
    assert b["income"] == 3000
    assert [c["category"] for c in b["spending_by_category"]] == ["dining"]
    assert [c["category"] for c in b["income_by_category"]] == ["salary"]


def test_breakdown_compares_with_the_period_before(db: Database):
    seed(db)
    b = period_breakdown(db, date(2026, 11, 1), date(2026, 11, 30))

    assert b["previous"] == {"start": "2026-10-02", "end": "2026-10-31", "spent": 100, "income": 3000}
    assert b["spent"] == 80
    assert b["change_pct"] == -20.0


def test_breakdown_rejects_backwards_range(db: Database):
    with pytest.raises(ValueError, match="on or before"):
        period_breakdown(db, date(2026, 12, 1), date(2026, 11, 1))


def test_api_breakdown(client):
    client.post("/api/transactions", json={"kind": "expense", "amount": 12, "category": "dining",
                                           "txn_date": "2026-11-15"})
    client.post("/api/transactions", json={"kind": "income", "amount": 900, "category": "loan",
                                           "txn_date": "2026-11-16"})
    r = client.get("/api/breakdown", params={"start": "2026-09-01", "end": "2026-11-30"})
    assert r.status_code == 200
    body = r.json()
    assert (body["spent"], body["income"]) == (12, 900)
    assert len(body["months"]) == 3

    r = client.get("/api/breakdown", params=[("start", "2026-09-01"), ("end", "2026-11-30"),
                                             ("category", "loan")])
    assert (r.json()["spent"], r.json()["income"]) == (0, 900)


def test_activity_date_range(db: Database):
    seed(db)
    one_day = db.list_activity(start=date(2026, 12, 1), end=date(2026, 12, 1))
    assert sorted(i["amount"] for i in one_day) == [20, 60, 500]  # dining, goal withdrawal, rental
    november = db.list_activity(start=date(2026, 11, 1), end=date(2026, 11, 30))
    assert {i["date"][:7] for i in november} == {"2026-11"}
    assert len(db.list_activity(start=date(2026, 12, 2))) == 0


def test_api_activity_for_one_day(client):
    client.post("/api/transactions", json={"kind": "expense", "amount": 7, "category": "dining",
                                           "txn_date": "2026-11-15"})
    client.post("/api/transactions", json={"kind": "expense", "amount": 9, "category": "dining",
                                           "txn_date": "2026-11-16"})
    items = client.get("/api/activity", params={"start": "2026-11-16", "end": "2026-11-16"}).json()["items"]
    assert [i["amount"] for i in items] == [9]


def test_month_insights_list_every_day(db: Database):
    seed(db)
    past = spending_insights(db, month="2026-11", today=date(2026, 12, 1))
    assert len(past["days"]) == 30
    assert past["days"][4] == {"date": "2026-11-05", "amount": 50}

    current = spending_insights(db, month="2026-12", today=date(2026, 12, 1))
    assert current["days"] == [{"date": "2026-12-01", "amount": 20}]


def test_api_breakdown_rejects_bad_input(client):
    assert client.get("/api/breakdown", params={"start": "2026-12-01", "end": "2026-11-01"}).status_code == 422
    assert client.get("/api/breakdown", params={"start": "2026-01-01", "end": "2026-02-01",
                                                "category": "lottery"}).status_code == 422
    assert client.get("/api/breakdown", params={"start": "2010-01-01", "end": "2026-02-01"}).status_code == 422
