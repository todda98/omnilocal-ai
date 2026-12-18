"""API REST del modulo Finanze (montate su /api/finance)."""
from __future__ import annotations

from datetime import date
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from . import repository as repo
from . import service
from .schemas import (
    AccountIn, AccountPatch, AnalyzeIn, BudgetIn, CategoryIn, CategoryPatch, HoldingIn, HoldingPatch, ImportIn,
    RecurringIn, RecurringPatch, TransactionIn, TransactionPatch,
)

router = APIRouter(prefix="/api/finance", tags=["finance"])


class CsvPreviewIn(BaseModel):
    csv_text: str


def _bad(exc: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/overview")
def finance_overview(owner_id: str = Query("default"), period: str = Query(""), account_id: str = Query("")) -> Dict[str, Any]:
    return service.overview(owner_id, period, account_id)


@router.post("/accounts")
def account_create(req: AccountIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    return {"account": repo.insert_account(owner_id, req.model_dump())}


@router.patch("/accounts/{account_id}")
def account_patch(account_id: str, req: AccountPatch, owner_id: str = Query("default")) -> Dict[str, Any]:
    row = repo.update_account(owner_id, account_id, req.model_dump(exclude_none=True))
    if not row:
        raise HTTPException(status_code=404, detail="Conto non trovato")
    return {"account": row}


@router.delete("/accounts/{account_id}")
def account_delete(account_id: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    if not repo.delete_account(owner_id, account_id):
        raise HTTPException(status_code=404, detail="Conto non trovato")
    return {"deleted": True, "id": account_id}


@router.get("/categories")
def categories_list(owner_id: str = Query("default")) -> Dict[str, Any]:
    service.ensure_categories(owner_id)
    return {"categories": repo.list_categories(owner_id)}


@router.post("/categories")
def category_create(req: CategoryIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    return {"category": repo.insert_category(owner_id, req.model_dump())}


@router.patch("/categories/{category_id}")
def category_patch(category_id: str, req: CategoryPatch, owner_id: str = Query("default")) -> Dict[str, Any]:
    row = repo.update_category(owner_id, category_id, req.model_dump(exclude_none=True))
    if not row:
        raise HTTPException(status_code=404, detail="Categoria non trovata")
    return {"category": row}


@router.delete("/categories/{category_id}")
def category_delete(category_id: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    if not repo.delete_category(owner_id, category_id):
        raise HTTPException(status_code=404, detail="Categoria non trovata")
    return {"deleted": True, "id": category_id}


@router.get("/transactions")
def transactions_list(
    owner_id: str = Query("default"), account_id: str = Query(""), category_id: str = Query(""),
    date_from: str = Query(""), date_to: str = Query(""), search: str = Query(""),
    limit: int = Query(500, ge=1, le=5000),
) -> Dict[str, Any]:
    return {"transactions": repo.list_transactions(owner_id, {
        "account_id": account_id, "category_id": category_id, "date_from": date_from,
        "date_to": date_to, "search": search, "limit": limit,
    })}


@router.post("/transactions")
def transaction_create(req: TransactionIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    if not repo.get_account(owner_id, req.account_id):
        raise HTTPException(status_code=400, detail="Conto non trovato")
    data = req.model_dump()
    if not data.get("date"):
        data["date"] = date.today().isoformat()
    if data.get("category_id"):
        # Una scelta manuale non viene sovrascritta dall'auto-categorizzazione.
        data["category_locked"] = True
        data["category_source"] = "manual"
    tx = repo.insert_transaction(owner_id, data)
    if not tx:
        raise HTTPException(status_code=400, detail="Transazione non salvata")
    return {"transaction": tx}


@router.patch("/transactions/{tx_id}")
def transaction_patch(tx_id: str, req: TransactionPatch, owner_id: str = Query("default")) -> Dict[str, Any]:
    patch = req.model_dump(exclude_none=True)
    if "category_id" in patch:
        patch["category_locked"] = True
        patch["category_source"] = "manual"
    row = repo.update_transaction(owner_id, tx_id, patch)
    if not row:
        raise HTTPException(status_code=404, detail="Transazione non trovata")
    return {"transaction": row}


@router.delete("/transactions/{tx_id}")
def transaction_delete(tx_id: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    if not repo.delete_transaction(owner_id, tx_id):
        raise HTTPException(status_code=404, detail="Transazione non trovata")
    return {"deleted": True, "id": tx_id}


@router.post("/budgets")
def budget_upsert(req: BudgetIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    period = req.period or service.current_period()
    return {"budget": repo.upsert_budget(owner_id, req.category_id, period, req.amount_limit)}


@router.delete("/budgets/{budget_id}")
def budget_delete(budget_id: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    if not repo.delete_budget(owner_id, budget_id):
        raise HTTPException(status_code=404, detail="Budget non trovato")
    return {"deleted": True, "id": budget_id}


@router.get("/recurring")
def recurring_list(owner_id: str = Query("default")) -> Dict[str, Any]:
    return {"recurring": repo.list_recurring(owner_id)}


@router.post("/recurring")
def recurring_create(req: RecurringIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    if not repo.get_account(owner_id, req.account_id):
        raise HTTPException(status_code=400, detail="Conto non trovato")
    data = req.model_dump()
    if not data.get("next_date"):
        data["next_date"] = date.today().isoformat()
    return {"recurring": repo.insert_recurring(owner_id, data)}


@router.patch("/recurring/{rid}")
def recurring_patch(rid: str, req: RecurringPatch, owner_id: str = Query("default")) -> Dict[str, Any]:
    row = repo.update_recurring(owner_id, rid, req.model_dump(exclude_none=True))
    if not row:
        raise HTTPException(status_code=404, detail="Ricorrente non trovata")
    return {"recurring": row}


@router.delete("/recurring/{rid}")
def recurring_delete(rid: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    if not repo.delete_recurring(owner_id, rid):
        raise HTTPException(status_code=404, detail="Ricorrente non trovata")
    return {"deleted": True, "id": rid}


@router.post("/recurring/{rid}/post")
def recurring_post(rid: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return service.post_recurring(owner_id, rid)
    except ValueError as exc:
        raise _bad(exc)


@router.post("/holdings")
def holding_create(req: HoldingIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    return {"holding": repo.insert_holding(owner_id, req.model_dump())}


@router.patch("/holdings/{hid}")
def holding_patch(hid: str, req: HoldingPatch, owner_id: str = Query("default")) -> Dict[str, Any]:
    row = repo.update_holding(owner_id, hid, req.model_dump(exclude_none=True))
    if not row:
        raise HTTPException(status_code=404, detail="Posizione non trovata")
    return {"holding": row}


@router.delete("/holdings/{hid}")
def holding_delete(hid: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    if not repo.delete_holding(owner_id, hid):
        raise HTTPException(status_code=404, detail="Posizione non trovata")
    return {"deleted": True, "id": hid}


@router.post("/import/preview")
def import_preview(req: CsvPreviewIn) -> Dict[str, Any]:
    return service.parse_csv_preview(req.csv_text)


@router.post("/import/analyze")
def import_analyze(req: AnalyzeIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return service.analyze_statement(
            owner_id, req.csv_text, req.mapping, req.invert_amounts, req.use_ai, req.max_rows
        )
    except ValueError as exc:
        raise _bad(exc)


@router.post("/import")
def import_csv(req: ImportIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return service.import_csv(owner_id, req.account_id, req.csv_text, req.mapping,
                                  req.invert_amounts, req.assignments)
    except ValueError as exc:
        raise _bad(exc)
