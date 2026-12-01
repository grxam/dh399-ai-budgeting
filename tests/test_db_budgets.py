import pytest
from datetime import date
from budget_ai.db.database import Database
from budget_ai.models import Receipt, LineItem, Budget, Goal

@pytest.fixture
def db():
    """Fixture to provide an in-memory database."""
    database = Database(":memory:")
    yield database
    database.close()

def test_budget_crud(db: Database):
    """Test setting, replacing, and deleting budgets."""
    # Set budget
    budget1 = Budget(category="groceries", monthly_limit=500.0)
    db.set_budget(budget1)
    budgets = db.list_budgets()
    assert len(budgets) == 1
    assert budgets[0]["category"] == "groceries"
    assert budgets[0]["monthly_limit"] == 500.0

    # Replace budget
    budget2 = Budget(category="groceries", monthly_limit=600.0)
    db.set_budget(budget2)
    budgets = db.list_budgets()
    assert len(budgets) == 1
    assert budgets[0]["monthly_limit"] == 600.0

    # Delete budget
    db.delete_budget("groceries")
    budgets = db.list_budgets()
    assert len(budgets) == 0

def test_goal_crud(db: Database):
    """Test adding goals and contributing to them."""
    goal = Goal(name="New Car", target_amount=20000.0, saved_amount=1000.0, target_date=date(2027, 1, 1))
    goal_id = db.add_goal(goal)
    assert goal_id > 0
    
    goals = db.list_goals()
    assert len(goals) == 1
    assert goals[0]["name"] == "New Car"
    assert goals[0]["saved_amount"] == 1000.0

    # Contribute
    db.contribute_to_goal(goal_id, 500.0)
    goals = db.list_goals()
    assert goals[0]["saved_amount"] == 1500.0

def test_contribute_to_missing_goal(db: Database):
    """Test that contributing to a missing goal raises ValueError."""
    with pytest.raises(ValueError, match="Goal with ID 999 does not exist"):
        db.contribute_to_goal(999, 100.0)

def test_contribute_negative_amount(db: Database):
    """Test that contributing a negative amount raises ValueError."""
    goal = Goal(name="Test", target_amount=100.0, saved_amount=0.0)
    goal_id = db.add_goal(goal)
    with pytest.raises(ValueError, match="Amount must be greater than zero"):
        db.contribute_to_goal(goal_id, -10.0)

def test_contribution_shows_in_activity_but_not_spending(db: Database):
    """A goal top-up is listed as savings activity and never counts as spending."""
    goal_id = db.add_goal(Goal(name="Holiday", target_amount=1000.0))
    db.contribute_to_goal(goal_id, 50.0, on=date(2026, 12, 1))

    items = db.list_activity(month="2026-12")
    assert len(items) == 1
    assert items[0]["source"] == "goal"
    assert items[0]["kind"] == "savings"
    assert items[0]["category"] == "savings"
    assert items[0]["title"] == "Holiday"
    assert items[0]["amount"] == 50.0
    assert items[0]["date"] == "2026-12-01"

    assert db.list_activity(kind="expense") == []
    assert db.list_activity(q="holi")[0]["source"] == "goal"
    assert db.spending_by_category_for_month("2026-12") == {}

def test_new_contribution_lists_above_same_day_receipts(db: Database):
    """A top-up made after several same-day receipts is the newest activity."""
    day = date(2026, 12, 1)
    for i in range(3):
        db.save_receipt(Receipt(merchant=f"Shop {i}", purchase_date=day, total=10.0))
    # Saved earlier in the day (the test runs too fast for distinct times).
    db.conn.execute("UPDATE receipts SET created_at = '2026-12-01 09:00:00.000'")
    goal_id = db.add_goal(Goal(name="Holiday", target_amount=1000.0))
    db.contribute_to_goal(goal_id, 50.0, on=day)

    assert db.list_activity(limit=1)[0]["source"] == "goal"

def test_withdrawal_shows_as_income(db: Database):
    """Taking money out of a goal lowers it and lists as income from the goal."""
    goal_id = db.add_goal(Goal(name="Holiday", target_amount=1000.0, saved_amount=200.0))
    db.withdraw_from_goal(goal_id, 75.0, on=date(2026, 12, 1))

    assert db.list_goals()[0]["saved_amount"] == 125.0
    item = db.list_activity()[0]
    assert (item["source"], item["kind"], item["category"]) == ("goal", "income", "savings")
    assert item["amount"] == 75.0
    assert item["title"] == "Holiday"
    assert db.list_activity(kind="income")[0]["source"] == "goal"
    assert db.list_activity(min_amount=70)[0]["amount"] == 75.0
    assert db.spending_by_category_for_month("2026-12") == {}

def test_withdrawal_limits(db: Database):
    """A withdrawal must be positive, no more than saved, and from a real goal."""
    goal_id = db.add_goal(Goal(name="Holiday", target_amount=1000.0, saved_amount=50.0))
    with pytest.raises(ValueError, match="at most 50.00"):
        db.withdraw_from_goal(goal_id, 60.0)
    with pytest.raises(ValueError, match="greater than zero"):
        db.withdraw_from_goal(goal_id, 0)
    with pytest.raises(ValueError, match="does not exist"):
        db.withdraw_from_goal(999, 10.0)
    db.withdraw_from_goal(goal_id, 50.0)
    assert db.list_goals()[0]["saved_amount"] == 0.0

def test_undo_withdrawal_puts_money_back(db: Database):
    """Undoing a withdrawal returns the amount to the goal."""
    goal_id = db.add_goal(Goal(name="Holiday", target_amount=1000.0, saved_amount=200.0))
    withdrawal_id = db.withdraw_from_goal(goal_id, 75.0)
    assert db.delete_goal_contribution(withdrawal_id) is True
    assert db.list_goals()[0]["saved_amount"] == 200.0
    assert db.list_activity() == []

def test_undo_contribution(db: Database):
    """Undoing a top-up removes it and takes the amount back off the goal."""
    goal_id = db.add_goal(Goal(name="Holiday", target_amount=1000.0, saved_amount=10.0))
    contribution_id = db.contribute_to_goal(goal_id, 50.0)

    assert db.delete_goal_contribution(contribution_id) is True
    assert db.list_goals()[0]["saved_amount"] == 10.0
    assert db.list_activity() == []
    assert db.delete_goal_contribution(contribution_id) is False

def test_contribution_kept_after_goal_deleted(db: Database):
    """Deleting a goal keeps its top-up history, and undoing one then is harmless."""
    goal_id = db.add_goal(Goal(name="Holiday", target_amount=1000.0))
    contribution_id = db.contribute_to_goal(goal_id, 50.0)
    db.delete_goal(goal_id)

    assert db.list_activity()[0]["title"] == "Holiday"
    assert db.delete_goal_contribution(contribution_id) is True

def test_spending_by_month_filtering(db: Database):
    """Test month filtering and exclusion of NULL dates."""
    # 2026-03
    db.save_receipt(Receipt(
        merchant="Store 1",
        total=100.0,
        purchase_date=date(2026, 3, 15),
        category="groceries",
        items=[LineItem(description="X", total_price=100.0, category="groceries")]
    ))
    # 2026-04
    db.save_receipt(Receipt(
        merchant="Store 2",
        total=200.0,
        purchase_date=date(2026, 4, 10),
        category="groceries",
        items=[LineItem(description="Y", total_price=200.0, category="groceries")]
    ))
    # NULL date
    db.save_receipt(Receipt(
        merchant="Store 3",
        total=300.0,
        purchase_date=None,
        category="groceries",
        items=[LineItem(description="Z", total_price=300.0, category="groceries")]
    ))

    # Check March
    march_spend = db.spending_by_category_for_month("2026-03")
    assert march_spend["groceries"] == 100.0
    
    # Check April
    april_spend = db.spending_by_category_for_month("2026-04")
    assert april_spend["groceries"] == 200.0
    
    # Check that NULL date is excluded (total spend should not include 300)
    # This is implicit as it's not in March or April.

def test_list_receipts_filtering_and_pagination(db: Database):
    """Test category filtering and pagination for receipts."""
    # Category A
    db.save_receipt(Receipt(
        merchant="A1",
        total=10.0,
        purchase_date=date(2026, 1, 1),
        category="groceries",
        items=[LineItem(description="X", total_price=10.0, category="groceries")]
    ))
    # Category A
    db.save_receipt(Receipt(
        merchant="A2",
        total=20.0,
        purchase_date=date(2026, 1, 2),
        category="groceries",
        items=[LineItem(description="Y", total_price=20.0, category="groceries")]
    ))
    # Category B
    db.save_receipt(Receipt(
        merchant="B1",
        total=30.0,
        purchase_date=date(2026, 1, 3),
        category="transport",
        items=[LineItem(description="Z", total_price=30.0, category="transport")]
    ))

    # List all - newest first (1-3, then 1-2, then 1-1)
    all_receipts = db.list_receipts()
    assert len(all_receipts) == 3
    assert all_receipts[0]["merchant"] == "B1"
    assert all_receipts[1]["merchant"] == "A2"
    assert all_receipts[2]["merchant"] == "A1"

    # Category filter
    groceries = db.list_receipts(category="groceries")
    assert len(groceries) == 2
    assert all(r["category"] == "groceries" for r in groceries)

    # Pagination
    page1 = db.list_receipts(limit=1, offset=0)
    page2 = db.list_receipts(limit=1, offset=1)
    assert len(page1) == 1
    assert page1[0]["merchant"] == "B1"
    assert len(page2) == 1
    assert page2[0]["merchant"] == "A2"

def test_get_receipt_with_items(db: Database):
    """Test retrieving a receipt with its items."""
    items = [
        LineItem(description="Item 1", total_price=5.0, category="groceries"),
        LineItem(description="Item 2", total_price=10.0, category="groceries")
    ]
    receipt = Receipt(
        merchant="Store",
        total=15.0,
        items=items,
        category="groceries"
    )
    receipt_id = db.save_receipt(receipt)
    
    full_receipt = db.get_receipt_with_items(receipt_id)
    assert full_receipt is not None
    assert full_receipt["merchant"] == "Store"
    assert len(full_receipt["items"]) == 2
    assert full_receipt["items"][0]["description"] == "Item 1"

def test_model_validators():
    """Test pydantic model validators for Budget and Goal."""
    # Budget category validation
    with pytest.raises(ValueError):
        Budget(category="invalid_category", monthly_limit=100.0)
    
    # Budget limit validation
    with pytest.raises(ValueError):
        Budget(category="groceries", monthly_limit=0)
    with pytest.raises(ValueError):
        Budget(category="groceries", monthly_limit=-10.0)

    # Goal name validation
    with pytest.raises(ValueError):
        Goal(name="", target_amount=100.0)

    # Goal amount validation
    with pytest.raises(ValueError):
        Goal(name="Test", target_amount=0)

    # Goal progress_pct cap
    goal_over = Goal(name="Over", target_amount=100.0, saved_amount=200.0)
    assert goal_over.progress_pct() == 100.0
    
    goal_under = Goal(name="Under", target_amount=100.0, saved_amount=50.0)
    assert goal_under.progress_pct() == 50.0

