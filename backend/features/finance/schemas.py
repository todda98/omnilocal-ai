"""Schemi Pydantic per Finanze."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    type: str = "checking"
    currency: str = "EUR"
    initial_balance: float = 0
    color: str = "#10b981"


class AccountPatch(BaseModel):
    name: Optional[str] = None
    type: Optional[str] = None
    currency: Optional[str] = None
    initial_balance: Optional[float] = None
    color: Optional[str] = None
    archived: Optional[bool] = None


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: str = Field(default="expense", pattern="^(expense|income)$")
    color: str = "#71717a"
    icon: str = ""
    keywords: str = ""


class CategoryPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    kind: Optional[str] = Field(default=None, pattern="^(expense|income)$")
    color: Optional[str] = None
    icon: Optional[str] = None
    keywords: Optional[str] = None


class TransactionIn(BaseModel):
    account_id: str
    category_id: str = ""
    amount: float
    description: str = ""
    merchant: str = ""
    note: str = ""
    date: str = ""


class TransactionPatch(BaseModel):
    account_id: Optional[str] = None
    category_id: Optional[str] = None
    amount: Optional[float] = None
    description: Optional[str] = None
    merchant: Optional[str] = None
    note: Optional[str] = None
    date: Optional[str] = None


class BudgetIn(BaseModel):
    category_id: str = ""
    period: str = ""
    amount_limit: float = Field(gt=0)


class RecurringIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    account_id: str
    category_id: str = ""
    amount: float
    frequency: str = Field(default="monthly", pattern="^(weekly|monthly|yearly)$")
    day_of_month: int = Field(default=1, ge=1, le=31)
    next_date: str = ""
    active: bool = True


class RecurringPatch(BaseModel):
    name: Optional[str] = None
    account_id: Optional[str] = None
    category_id: Optional[str] = None
    amount: Optional[float] = None
    frequency: Optional[str] = None
    day_of_month: Optional[int] = None
    next_date: Optional[str] = None
    active: Optional[bool] = None


class HoldingIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    ticker: str = ""
    asset_type: str = "etf"
    quantity: float = Field(ge=0)
    avg_price: float = Field(ge=0)
    current_price: float = Field(default=0, ge=0)
    currency: str = "EUR"


class HoldingPatch(BaseModel):
    name: Optional[str] = None
    ticker: Optional[str] = None
    asset_type: Optional[str] = None
    quantity: Optional[float] = None
    avg_price: Optional[float] = None
    current_price: Optional[float] = None
    currency: Optional[str] = None


class ImportIn(BaseModel):
    account_id: str
    csv_text: str
    mapping: dict = Field(default_factory=dict)
    invert_amounts: bool = False
    # Assegnazioni riviste dall'utente/AI: {indice_riga_dati: category_id}.
    assignments: dict = Field(default_factory=dict)


class AnalyzeIn(BaseModel):
    csv_text: str
    mapping: dict = Field(default_factory=dict)
    invert_amounts: bool = False
    use_ai: bool = True
    max_rows: int = Field(default=500, ge=1, le=2000)
