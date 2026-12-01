import os
import tempfile
from datetime import date
from typing import List, Literal, Optional, Dict, Any
from fastapi import FastAPI, Depends, HTTPException, Query, status, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from budget_ai.db.database import Database
from budget_ai.budgets import budget_report
from budget_ai.insights import notifications, period_breakdown, spending_insights
from budget_ai.models import CATEGORIES, INCOME_CATEGORIES, Budget, Goal, Receipt, LineItem, Transaction
from budget_ai.vision.agent import VisionAgent
from budget_ai.reasoning.agent import ReasoningAgent
from budget_ai.api.deps import get_db, get_client
from openai import OpenAI

# Load config
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",")

# Optional ?month=YYYY-MM query parameter, rejected with 422 if malformed.
MonthParam = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")

app = FastAPI(title="Budget AI")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models for request bodies
class ReceiptCreate(BaseModel):
    merchant: str
    purchase_date: Optional[str] = None
    currency: str = "USD"
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    total: float
    category: str = "other"
    items: List[LineItem] = []
    confidence: float = 1.0

class BudgetCreate(BaseModel):
    monthly_limit: float

class GoalCreate(BaseModel):
    name: str
    target_amount: float
    saved_amount: float = 0.0
    target_date: Optional[str] = None
    description: Optional[str] = None
    icon: Optional[str] = None

class GoalContribute(BaseModel):
    amount: float

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)

class ChatRequest(BaseModel):
    messages: List[ChatMessage] = Field(..., min_length=1, max_length=20)
    month: Optional[str] = Field(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")

    @field_validator("messages")
    @classmethod
    def ends_with_question(cls, messages: List[ChatMessage]) -> List[ChatMessage]:
        if messages[-1].role != "user":
            raise ValueError("The last message must be the user's question")
        return messages

class AdviceRequest(BaseModel):
    question: str
    brief: bool = False  # True: a one- or two-sentence tip instead of the full report

# Endpoints

@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/api/categories")
def list_categories():
    return CATEGORIES

@app.get("/api/report")
def get_report(month: Optional[str] = MonthParam, db: Database = Depends(get_db)):
    try:
        return budget_report(db, month=month)
    except Exception as e:
        raise HTTPException(status_code=502, detail="Internal server error during report generation")

@app.get("/api/spending")
def get_spending(month: Optional[str] = MonthParam, db: Database = Depends(get_db)):
    try:
        if month:
            return db.spending_by_category_for_month(month)
        return db.spending_by_category()
    except Exception as e:
        raise HTTPException(status_code=502, detail="Internal server error during spending calculation")

@app.get("/api/receipts")
def list_receipts(
    limit: int = 20, 
    offset: int = 0, 
    category: Optional[str] = None, 
    db: Database = Depends(get_db)
):
    try:
        items = db.list_receipts(limit=limit, offset=offset, category=category)
        return {"items": items, "limit": limit, "offset": offset}
    except Exception as e:
        raise HTTPException(status_code=502, detail="Internal server error during receipt listing")

@app.get("/api/receipts/{receipt_id}")
def get_receipt(receipt_id: int, db: Database = Depends(get_db)):
    receipt = db.get_receipt_with_items(receipt_id)
    if not receipt:
        raise HTTPException(status_code=404, detail="Receipt not found")
    return receipt

@app.delete("/api/receipts/{receipt_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_receipt(receipt_id: int, db: Database = Depends(get_db)):
    if not db.delete_receipt(receipt_id):
        raise HTTPException(status_code=404, detail="Receipt not found")
    return None

@app.get("/api/activity")
def list_activity(
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
    month: Optional[str] = MonthParam,
    q: Optional[str] = Query(None, max_length=100),
    category: Optional[str] = None,
    kind: Optional[Literal["expense", "income", "savings"]] = None,
    min_amount: Optional[float] = Query(None, ge=0),
    max_amount: Optional[float] = Query(None, ge=0),
    start: Optional[date] = None,
    end: Optional[date] = None,
    db: Database = Depends(get_db),
):
    """Scanned receipts, manual transactions and goal top-ups together, newest first.

    q searches stores, descriptions, goal names and receipt line items; the
    other parameters filter by category, kind, amount range and dates
    (start and end are inclusive; pass both as the same day for one day).
    """
    if category is not None and category not in CATEGORIES and category not in INCOME_CATEGORIES and category != "savings":
        raise HTTPException(status_code=422, detail=f"Unknown category: {category!r}")
    items = db.list_activity(
        limit=limit, offset=offset, month=month, q=q, category=category,
        kind=kind, min_amount=min_amount, max_amount=max_amount, start=start, end=end,
    )
    return {"items": items, "limit": limit, "offset": offset}

@app.post("/api/transactions", status_code=status.HTTP_201_CREATED)
def add_transaction(txn: Transaction, db: Database = Depends(get_db)):
    """Add a manual expense or income."""
    return {"id": db.add_transaction(txn)}

@app.put("/api/transactions/{txn_id}")
def update_transaction(txn_id: int, txn: Transaction, db: Database = Depends(get_db)):
    """Replace a manual expense or income."""
    if not db.update_transaction(txn_id, txn):
        raise HTTPException(status_code=404, detail="Transaction not found")
    return {"id": txn_id}

@app.delete("/api/transactions/{txn_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(txn_id: int, db: Database = Depends(get_db)):
    if not db.delete_transaction(txn_id):
        raise HTTPException(status_code=404, detail="Transaction not found")
    return None

@app.get("/api/insights")
def get_insights(month: Optional[str] = MonthParam, db: Database = Depends(get_db)):
    """Month-to-date spending vs last month, last 7 days, and spending by category."""
    return spending_insights(db, month=month)

@app.get("/api/breakdown")
def get_breakdown(
    start: date,
    end: date,
    category: List[str] = Query(default=[]),
    db: Database = Depends(get_db),
):
    """Spending and income over any date range, by month and by category.

    Repeat category to keep only those categories (expense or income).
    """
    known = set(CATEGORIES) | set(INCOME_CATEGORIES) | {"savings"}
    unknown = [c for c in category if c not in known]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown category: {unknown[0]!r}")
    if (end - start).days > 366 * 5:
        raise HTTPException(status_code=422, detail="Pick a range of five years or less")
    try:
        return period_breakdown(db, start, end, categories=category or None)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

@app.get("/api/notifications")
def get_notifications(month: Optional[str] = MonthParam, db: Database = Depends(get_db)):
    """Budget and goal alerts, most urgent first."""
    return notifications(db, month=month)

@app.post("/api/receipts/extract", status_code=status.HTTP_200_OK)
async def extract_receipt(file: UploadFile = File(...)):
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image files are allowed")
    if file.size > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size exceeds 10 MB limit")
    
    with tempfile.NamedTemporaryFile(delete=False, suffix=f".{file.filename.split('.')[-1]}") as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    try:
        client = get_client()
        model = os.getenv("VISION_MODEL", "gemma")
        agent = VisionAgent(client, model)
        receipt = agent.extract(tmp_path)
        
        warnings = receipt.review_warnings()
        needs_review = receipt.confidence < 0.6 or len(warnings) > 0
        
        return {"receipt": receipt, "warnings": warnings, "needs_review": needs_review}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Vision agent error: {str(e)}")
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

@app.post("/api/receipts", status_code=status.HTTP_201_CREATED)
def save_receipt(receipt_data: ReceiptCreate, db: Database = Depends(get_db)):
    try:
        receipt = Receipt(**receipt_data.model_dump())
        receipt_id = db.save_receipt(receipt)
        return {"id": receipt_id}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error saving receipt: {str(e)}")

@app.put("/api/receipts/{receipt_id}")
def update_receipt(receipt_id: int, receipt_data: ReceiptCreate, db: Database = Depends(get_db)):
    """Replace a receipt's details and line items."""
    try:
        receipt = Receipt(**receipt_data.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if not db.update_receipt(receipt_id, receipt):
        raise HTTPException(status_code=404, detail="Receipt not found")
    return {"id": receipt_id}

@app.get("/api/budgets")
def list_budgets(db: Database = Depends(get_db)):
    return budget_report(db)["budgets"]

@app.put("/api/budgets/{category}")
def set_budget(category: str, budget_data: BudgetCreate, db: Database = Depends(get_db)):
    try:
        budget = Budget(category=category, monthly_limit=budget_data.monthly_limit)
        db.set_budget(budget)
        return {"status": "success"}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error setting budget: {str(e)}")

@app.delete("/api/budgets/{category}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(category: str, db: Database = Depends(get_db)):
    db.delete_budget(category)
    return None

@app.get("/api/goals")
def list_goals(db: Database = Depends(get_db)):
    return budget_report(db)["goals"]

@app.post("/api/goals", status_code=status.HTTP_201_CREATED)
def add_goal(goal_data: GoalCreate, db: Database = Depends(get_db)):
    try:
        goal = Goal(**goal_data.model_dump())
        goal_id = db.add_goal(goal)
        return {"id": goal_id}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error adding goal: {str(e)}")

@app.post("/api/goals/{goal_id}/contribute")
def contribute_to_goal(goal_id: int, goal_data: GoalContribute, db: Database = Depends(get_db)):
    try:
        contribution_id = db.contribute_to_goal(goal_id, goal_data.amount)
        return {"status": "success", "id": contribution_id}
    except ValueError as e:
        if "does not exist" in str(e).lower():
            raise HTTPException(status_code=404, detail=str(e))
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error contributing to goal: {str(e)}")

@app.post("/api/goals/{goal_id}/withdraw")
def withdraw_from_goal(goal_id: int, goal_data: GoalContribute, db: Database = Depends(get_db)):
    """Take money out of a goal; it shows in activity as income."""
    try:
        withdrawal_id = db.withdraw_from_goal(goal_id, goal_data.amount)
    except ValueError as e:
        if "does not exist" in str(e).lower():
            raise HTTPException(status_code=404, detail=str(e)) from e
        raise HTTPException(status_code=422, detail=str(e)) from e
    return {"status": "success", "id": withdrawal_id}

@app.delete("/api/goal-contributions/{contribution_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal_contribution(contribution_id: int, db: Database = Depends(get_db)):
    """Undo a goal top-up or withdrawal; the goal's saved amount is put back."""
    if not db.delete_goal_contribution(contribution_id):
        raise HTTPException(status_code=404, detail="Goal entry not found")
    return None

@app.delete("/api/goals/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(goal_id: int, db: Database = Depends(get_db)):
    db.delete_goal(goal_id)
    return None

@app.post("/api/advice")
def get_advice(advice_data: AdviceRequest, db: Database = Depends(get_db)):
    try:
        client = get_client()
        model = os.getenv("REASONING_MODEL", "gemma")
        agent = ReasoningAgent(db, client, model)
        answer = agent.advise(advice_data.question, brief=advice_data.brief)
        return {
            "answer": answer,
            "disclaimer": "General budgeting suggestions, not licensed financial advice."
        }
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Reasoning agent error: {str(e)}")

@app.post("/api/chat")
def chat(chat_data: ChatRequest, db: Database = Depends(get_db)):
    """Answer the latest question in an Ask conversation, using the user's data."""
    try:
        client = get_client()
        model = os.getenv("REASONING_MODEL", "gemma")
        agent = ReasoningAgent(db, client, model)
        answer = agent.chat([m.model_dump() for m in chat_data.messages], month=chat_data.month)
    except Exception:
        raise HTTPException(status_code=502, detail="The AI couldn't answer right now. Is the model running?")
    return {
        "answer": answer,
        "disclaimer": "General budgeting help, not licensed financial advice.",
    }
