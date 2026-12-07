"""The M4 endpoints (02_ARCHITECTURE §4). /risk/explain comes in M5, /message/analyze in O1.

Every handler is a plain `def`: FastAPI runs it in a worker thread, and each request gets its
own DuckDB cursor (a cursor is a separate connection to the same read-only database), because
one DuckDB connection must not be used by two threads at once.
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request

from fraudtrace import config
from fraudtrace.api import queries
from fraudtrace.api.schemas import (AccountSummary, ApiError, Health, SearchFilters, SensitivityRequest,
                                    TraceRequest, TransactionPage, TransactionRecord)
from fraudtrace.tracing.engine import trace
from fraudtrace.tracing.models import SensitivityResult, TraceResult
from fraudtrace.tracing.sensitivity import sensitivity
from fraudtrace.tracing.store import TransactionStore

ERRORS = {401: {"model": ApiError, "description": "missing or wrong X-Internal-Key"},
          422: {"model": ApiError, "description": "invalid parameters"}}
NOT_FOUND = {404: {"model": ApiError, "description": "not found"}}

router = APIRouter(responses=ERRORS)


def cursor(request: Request):
    """One DuckDB cursor per request, closed afterwards."""
    cur = request.app.state.con.cursor()
    try:
        yield cur
    finally:
        cur.close()


@router.get("/health", response_model=Health, tags=["service"])
def health(cur=Depends(cursor)) -> Health:
    return Health(status="ok", data_version=TransactionStore(cur).data_version(),
                  engine_version=config.ENGINE_VERSION, pipeline_version=config.PIPELINE_VERSION)


@router.get("/transactions/search", response_model=TransactionPage, tags=["transactions"])
def search_transactions(
        bank: Optional[str] = None, account: Optional[str] = None,
        from_ts: Optional[datetime] = Query(None, description="inclusive, e.g. 2022-09-03T10:00"),
        to_ts: Optional[datetime] = Query(None, description="inclusive"),
        min_usd: Optional[float] = Query(None, ge=0), max_usd: Optional[float] = Query(None, ge=0),
        limit: int = Query(config.API_SEARCH_LIMIT_DEFAULT, ge=1, le=config.API_SEARCH_LIMIT_MAX),
        offset: int = Query(0, ge=0), cur=Depends(cursor)) -> TransactionPage:
    filters = SearchFilters(bank=bank, account=account, from_ts=from_ts, to_ts=to_ts, min_usd=min_usd, max_usd=max_usd)
    total, items = queries.search(cur, filters, limit, offset)
    return TransactionPage(total=total, limit=limit, offset=offset, items=items)


@router.get("/transactions/{tx_id}", response_model=TransactionRecord, responses=NOT_FOUND, tags=["transactions"])
def get_transaction(tx_id: int = Path(ge=1), cur=Depends(cursor)) -> TransactionRecord:
    rec = queries.transaction(cur, tx_id)
    if rec is None:
        raise HTTPException(404, f"transaction {tx_id} does not exist")
    return rec


@router.get("/accounts/{account_key}/summary", response_model=AccountSummary, responses=NOT_FOUND, tags=["accounts"])
def get_account_summary(account_key: str, cur=Depends(cursor)) -> AccountSummary:
    summary = queries.account_summary(cur, account_key)
    if summary is None:
        raise HTTPException(404, f"account {account_key} does not exist")
    return summary


@router.post("/trace", response_model=TraceResult, responses=NOT_FOUND, tags=["tracing"])
def run_trace(body: TraceRequest, cur=Depends(cursor)) -> TraceResult:
    return trace(TransactionStore(cur), body.to_params())


@router.post("/trace/sensitivity", response_model=SensitivityResult, responses=NOT_FOUND, tags=["tracing"])
def run_sensitivity(body: SensitivityRequest, cur=Depends(cursor)) -> SensitivityResult:
    return sensitivity(TransactionStore(cur), body.to_params())
