"""The analytics endpoints (02_ARCHITECTURE §4): M4 lookups and tracing, M5 /risk/explain.
/message/analyze is the optional O1 (scam-message checker).

Every handler is a plain `def`: FastAPI runs it in a worker thread, and each request gets its
own DuckDB cursor (a cursor is a separate connection to the same read-only database), because
one DuckDB connection must not be used by two threads at once.
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request

from fraudtrace import config
from fraudtrace.api import queries
from fraudtrace.api.schemas import (AccountSummary, ApiError, Health, MessageAnalysis, MessageAnalyzeRequest,
                                    RiskExplainRequest, RiskExplainResponse,
                                    SearchFilters, SensitivityRequest, TraceRequest, TransactionPage,
                                    TransactionRecord)
from fraudtrace.message.checker import CheckerNotTrained, MessageChecker
from fraudtrace.risk import explain as risk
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
    info = risk.deployed_model_info(cur)
    return Health(status="ok", data_version=TransactionStore(cur).data_version(),
                  engine_version=config.ENGINE_VERSION, pipeline_version=config.PIPELINE_VERSION,
                  model_version=info["model_version"] if info else None)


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


UNAVAILABLE = {503: {"model": ApiError, "description": "risk model not trained (run make train)"}}


def deployed_model(request: Request, cur) -> risk.RiskModel:
    """The deployed model, loaded once and reloaded if `make train` stored a new version."""
    info = risk.deployed_model_info(cur)
    if info is None:
        raise HTTPException(503, "risk model not trained: run `make train`")
    current = getattr(request.app.state, "risk_model", None)
    if current is None or current.version != info["model_version"]:
        try:
            request.app.state.risk_model = risk.RiskModel.load(cur)
        except risk.ModelNotTrained as e:
            raise HTTPException(503, str(e))
    return request.app.state.risk_model


@router.post("/risk/explain", response_model=RiskExplainResponse, responses=UNAVAILABLE, tags=["risk"])
def explain_risk(body: RiskExplainRequest, request: Request, cur=Depends(cursor)) -> RiskExplainResponse:
    """Score, SHAP values and the top-3 plain-language reasons for up to 500 transactions.
    Supporting evidence only: it never changes a trace."""
    model = deployed_model(request, cur)
    return RiskExplainResponse(model_version=model.version, note=risk.NOTE, items=risk.explain(cur, model, body.tx_ids))


CHECKER_UNAVAILABLE = {503: {"model": ApiError, "description": "message checker not trained (run make train-message)"}}


def message_checker(request: Request) -> MessageChecker:
    """Loaded once from data/models/ (tests may put their own checker in app.state)."""
    checker = getattr(request.app.state, "message_checker", None)
    if checker is None:
        try:
            checker = request.app.state.message_checker = MessageChecker.load()
        except CheckerNotTrained as e:
            raise HTTPException(503, str(e))
    return checker


@router.post("/message/analyze", response_model=MessageAnalysis, responses=CHECKER_UNAVAILABLE, tags=["message"])
def analyze_message(body: MessageAnalyzeRequest, request: Request) -> MessageAnalysis:
    """Optional O1: scam cues, identifiers mentioned, then a spam-likelihood score for one victim-supplied
    message. Uses no database and takes no transaction: nothing links a message to a transaction (TC15)."""
    return MessageAnalysis(**message_checker(request).analyze(body.text))
