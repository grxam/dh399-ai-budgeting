"""Demo data for presentations, shaped like the team's Figma frames.

All dates are worked out from `today`, so the demo always shows the current
month part-way through, last month for comparison, and a busy last week.
Behind that sit two years of history (HISTORY_MONTHS), so the 3-month,
6-month and 1-year Insights views have something to show: everyday
spending with seasonal bumps, pay and other income in every income
category, and monthly goal top-ups with one withdrawal.
"""
import os
import random
from calendar import monthrange
from datetime import date, timedelta

from budget_ai.db.database import Database
from budget_ai.models import Budget, Goal, Receipt, Transaction

DEFAULT_DEMO_PATH = "data/demo.db"

BUDGETS = {
    "housing": 1500, "groceries": 500, "dining": 250, "transport": 300,
    "utilities": 450, "shopping": 500, "other": 500,
}

# Months of history before last month (so about two years in all).
HISTORY_MONTHS = 22

GROCERS = ["Fresh Market", "Whole Foods", "Corner Grocer", "Fresh Market", "Bulk Barn"]
SHOPS = ["Outdoor Store", "City Books", "Home Goods", "Shoe Spot", "Tech Hub"]
DINING = ["Dinner out", "Lunch with friends", "Pizza night", "Sushi", "Brunch"]


def _months_back(first: date, n: int) -> date:
    """The first day of the month n months before `first`."""
    year, month = divmod(first.year * 12 + (first.month - 1) - n, 12)
    return date(year, month + 1, 1)


def _on(month_first: date, day: int) -> date:
    """Day `day` of the month, moved back to the last day if the month is shorter."""
    return month_first.replace(day=min(day, monthrange(month_first.year, month_first.month)[1]))


def seed_demo(path: str = DEFAULT_DEMO_PATH, today: date | None = None, force: bool = False) -> None:
    """Create a demo database at `path`.

    Raises FileExistsError if the file exists and force is False, so real
    data is never overwritten by accident.
    """
    today = today or date.today()
    if os.path.exists(path):
        if not force:
            raise FileExistsError(f"{path} already exists; use --force to replace it")
        os.remove(path)

    db = Database(path)
    try:
        _fill(db, today)
    finally:
        db.close()


def _fill(db: Database, today: date) -> None:
    rng = random.Random(4)  # same demo every time
    first = today.replace(day=1)
    # Keep this month's dates between the 1st and today.
    def day(n: int) -> date:
        return min(first + timedelta(days=n), today)

    def receipt(merchant: str, total: float, when: date, category: str) -> None:
        db.save_receipt(Receipt(merchant=merchant, total=total, purchase_date=when, category=category))

    def expense(description: str, amount: float, when: date, category: str) -> None:
        if when >= first:  # don't spill into last month
            db.add_transaction(Transaction(kind="expense", amount=amount, description=description,
                                           txn_date=when, category=category))

    for category, limit in BUDGETS.items():
        db.set_budget(Budget(category=category, monthly_limit=limit))

    # This month
    receipt("Landlord", 1500, first, "housing")
    receipt("Metro card", 150, day(2), "transport")
    receipt("City Power", 140, day(4), "utilities")
    receipt("Fibre Co", 110, day(6), "utilities")
    receipt("Outdoor Store", 150, day(9), "shopping")
    for i, amount in enumerate([48.20, 61.50, 72.00, 73.50]):
        receipt("Fresh Market", amount, day(2 + i * 5), "groceries")
    receipt("Whole Foods", 64.80, today, "groceries")
    for i, amount in enumerate([22.00, 38.50, 41.00, 27.50, 45.50]):
        expense("Dinner out", amount, today - timedelta(days=1 + i * 3), "dining")
    expense("Coffee break", 5.50, today, "dining")
    db.add_transaction(Transaction(kind="income", amount=3200, description="Payday",
                                   category="salary",
                                   txn_date=max(today - timedelta(days=1), first)))

    # Last month, for the Insights comparison
    prev_first = (first - timedelta(days=1)).replace(day=1)
    receipt("Landlord", 1500, prev_first, "housing")
    for i in range(22):
        receipt("Various", round(rng.uniform(20, 70), 2), prev_first + timedelta(days=i + 1),
                rng.choice(["groceries", "dining", "shopping", "transport"]))
    _income_month(db, rng, prev_first, months_ago=1)

    # Two years of history before that, oldest first
    for n in range(HISTORY_MONTHS + 1, 1, -1):
        month_first = _months_back(first, n)
        _spending_month(db, rng, month_first, months_ago=n)
        _income_month(db, rng, month_first, months_ago=n)

    _goals(db, first, today)


def _spending_month(db: Database, rng: random.Random, m: date, months_ago: int) -> None:
    """A typical month of spending, with a few seasonal extras."""
    def receipt(merchant: str, total: float, day: int, category: str) -> None:
        db.save_receipt(Receipt(merchant=merchant, total=round(total, 2), purchase_date=_on(m, day),
                                category=category))

    def expense(description: str, amount: float, day: int, category: str) -> None:
        db.add_transaction(Transaction(kind="expense", amount=round(amount, 2), description=description,
                                       txn_date=_on(m, day), category=category))

    receipt("Landlord", 1500 if months_ago <= 14 else 1450, 1, "housing")  # rent went up
    receipt("Metro card", 150, 2, "transport")
    # Heating pushes the power bill up in winter.
    receipt("City Power", rng.uniform(150, 190) if m.month in (12, 1, 2) else rng.uniform(95, 135), 4, "utilities")
    receipt("Fibre Co", 110, 6, "utilities")
    for i in range(rng.randint(5, 7)):
        receipt(rng.choice(GROCERS), rng.uniform(35, 85), 3 + i * 4, "groceries")
    for i in range(rng.randint(3, 6)):
        expense(rng.choice(DINING), rng.uniform(18, 55), 5 + i * 5, "dining")
    for _ in range(rng.randint(1, 2)):
        receipt(rng.choice(SHOPS), rng.uniform(30, 140), rng.randint(8, 26), "shopping")
    if rng.random() < 0.7:
        expense(rng.choice(["Movie night", "Concert", "Game"]), rng.uniform(15, 90), rng.randint(10, 27),
                "entertainment")
    if rng.random() < 0.3:
        receipt("Pharmacy", rng.uniform(12, 60), rng.randint(5, 25), "health")
    if m.month in (1, 9):
        receipt("Campus Bookstore", rng.uniform(180, 320), 8, "education")
    if m.month == 12:
        receipt("Holiday gifts", rng.uniform(250, 400), 18, "shopping")
    if m.month == 7:
        receipt("Air Canada", rng.uniform(380, 520), 12, "transport")
    if m.month == 11:
        receipt("Winter coat", 210, 14, "shopping")


def _income_month(db: Database, rng: random.Random, m: date, months_ago: int) -> None:
    """Pay at the end of every month, plus the other kinds of income now and then."""
    def income(description: str, amount: float, day: int, category: str) -> None:
        db.add_transaction(Transaction(kind="income", amount=round(amount, 2), description=description,
                                       txn_date=_on(m, day), category=category))

    income("Payday", 3200 if months_ago <= 12 else 3000, 31, "salary")  # a raise a year ago
    if months_ago <= 10:
        income("Basement rent", 850, 1, "rental")
    if m.month in (1, 9):
        income("Study grant", 1500, 5, "grant")
    if m.month == 12:
        income("Holiday gift", 200, 24, "gift")
    if m.month == 4:
        income("Birthday gift", 100, 14, "gift")
    if months_ago == 18:
        income("Car loan", 2000, 10, "loan")
    if rng.random() < 0.25:
        income("Store refund", rng.uniform(20, 80), rng.randint(5, 25), "refund")


def _goals(db: Database, first: date, today: date) -> None:
    """The three goals, built up by a top-up each month for the past year.

    Starting amounts are set so each goal ends at the figure in the design
    (3,600, 2,400 and 1,200), with one withdrawal from the emergency fund.
    """
    emergency = db.add_goal(Goal(name="Emergency fund", description="Build your safety net", icon="shield",
                                 target_amount=6000, saved_amount=900))
    summer = db.add_goal(Goal(name="Summer escape", description="A well-earned adventure", icon="sun",
                              target_amount=4000, saved_amount=0,
                              target_date=date(today.year + 1, 6, 1)))
    laptop = db.add_goal(Goal(name="New laptop", description="An upgrade worth saving for", icon="laptop",
                              target_amount=2000, saved_amount=0))
    for n in range(12, 0, -1):
        on = _on(_months_back(first, n), 2)
        db.contribute_to_goal(emergency, 250, on=on)
        db.contribute_to_goal(summer, 200, on=on)
        db.contribute_to_goal(laptop, 100, on=on)
        if n == 7:
            db.withdraw_from_goal(emergency, 300, on=_on(_months_back(first, n), 20))  # car repair
