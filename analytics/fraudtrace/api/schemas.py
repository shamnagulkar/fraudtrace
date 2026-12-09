"""Request and response shapes of the analytics API (02_ARCHITECTURE §4 and §6).

TraceResult and SensitivityResult come from tracing/models.py, so the API returns exactly what
the engine produces. No model here has a field for ground truth (is_laundering, attempts):
the label-leak test checks every response.
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from fraudtrace import config
from fraudtrace.tracing.models import Method, OpeningBalanceMode, TraceParams

W_MIN, W_MAX = config.API_WINDOW_HOURS_RANGE
H_MIN, H_MAX = config.API_HOP_LIMIT_RANGE
N_MIN, N_MAX = config.API_MAX_ACCOUNTS_RANGE


class SensitivityRequest(BaseModel):
    """TraceParams without `method`, with the user-facing bounds (02 §7, D31).
    Unknown fields are rejected, so a typo never silently falls back to a default."""
    model_config = ConfigDict(extra="forbid")
    source_tx_id: int = Field(ge=1)
    window_hours: float = Field(config.TRACE_WINDOW_HOURS, ge=W_MIN, le=W_MAX)
    hop_limit: int = Field(config.TRACE_HOP_LIMIT, ge=H_MIN, le=H_MAX)
    min_follow_usd: Optional[float] = Field(config.TRACE_MIN_FOLLOW_USD, ge=0)
    max_accounts: int = Field(config.TRACE_MAX_ACCOUNTS, ge=N_MIN, le=N_MAX)
    opening_balance_mode: OpeningBalanceMode = OpeningBalanceMode(config.TRACE_OPENING_BALANCE_MODE)

    def to_params(self, method: Method = Method(config.TRACE_METHOD)) -> TraceParams:
        return TraceParams(method=method, **self.model_dump())


class TraceRequest(SensitivityRequest):
    method: Method = Method(config.TRACE_METHOD)

    def to_params(self, method=None) -> TraceParams:
        return TraceParams(**self.model_dump())


class Health(BaseModel):
    status: str
    data_version: str
    engine_version: str
    pipeline_version: str
    model_version: Optional[str] = None       # deployed risk model (null until `make train`)


class TransactionRecord(BaseModel):
    """FR7: all original fields except the ground-truth label, plus the USD amount."""
    tx_id: int
    ts: str
    from_bank: str
    from_account: str
    from_key: str
    to_bank: str
    to_account: str
    to_key: str
    amount_paid: float
    payment_currency: str
    amount_received: float
    receiving_currency: str
    payment_format: str
    amount_usd: float
    is_self_transfer: bool
    risk_score: Optional[float] = None
    # SCORED | NOT_SCORED_SELF_TRANSFER | NOT_AVAILABLE (model not trained). A missing score is
    # never shown as 0 or "safe".
    risk_score_status: str = "NOT_AVAILABLE"
    risk_model_version: Optional[str] = None


class TransactionPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[TransactionRecord]


class AccountSummary(BaseModel):
    account_key: str
    bank: str
    account: str
    bank_name: Optional[str] = None
    entity_name: Optional[str] = None
    first_seen: Optional[str] = None
    last_seen: Optional[str] = None
    in_count: int
    in_usd: float
    out_count: int
    out_usd: float
    self_transfer_count: int


class RiskExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tx_ids: list[int] = Field(min_length=1, max_length=config.RISK_EXPLAIN_MAX_TX)


class RiskReason(BaseModel):
    feature: str
    value: Optional[float] = None
    shap: float                                # contribution to the margin (log-odds)
    tx_id: int                                 # the transaction the reason is about
    text: str


class RiskExplanation(BaseModel):
    tx_id: int
    status: str                                # SCORED | NOT_SCORED_SELF_TRANSFER | NOT_FOUND | NOT_AVAILABLE
    message: Optional[str] = None
    score: Optional[float] = None
    model_version: Optional[str] = None
    base_value: Optional[float] = None
    margin: Optional[float] = None             # base_value + sum(shap_values) (TC14)
    top_reasons: list[RiskReason] = []
    shap_values: dict[str, float] = {}
    feature_values: dict[str, Optional[float]] = {}
    period: Optional[str] = None               # TRAINING_PERIOD | VALIDATION_PERIOD | TEST_PERIOD | OUTSIDE_VALIDATED_PERIOD
    period_note: Optional[str] = None
    note: Optional[str] = None


class RiskExplainResponse(BaseModel):
    model_version: str
    note: str
    items: list[RiskExplanation]


class MessageAnalyzeRequest(BaseModel):
    """One victim-supplied message, pasted by the investigator (optional O1). No transaction field:
    the analysis never links a message to a transaction (TC15)."""
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=config.MESSAGE_MAX_CHARS)


class MessageCue(BaseModel):
    code: str                                  # LINK | URGENCY | ACCOUNT_THREAT | CREDENTIAL_REQUEST | PRIZE_OR_REFUND | PAYMENT_REQUEST
    description: str
    evidence: str                              # the words that triggered the cue


class MessageIdentifier(BaseModel):
    type: str                                  # URL | PHONE | UPI_ID | ACCOUNT_NUMBER
    value: str


class MessageTerm(BaseModel):
    term: str
    weight: float                              # > 0 towards spam, < 0 towards genuine


class MessageAnalysis(BaseModel):
    cues: list[MessageCue]
    identifiers: list[MessageIdentifier]
    score: float
    score_title: str
    score_band: str                            # LIKELY_SCAM | UNCLEAR | LIKELY_GENUINE (not called 'label': that word means ground truth here)
    top_terms: list[MessageTerm]
    checker_version: str
    note: str


class ApiError(BaseModel):
    """The one error shape, shared with the backend (02 §5)."""
    timestamp: str
    status: int
    error: str
    message: str
    path: str


class SearchFilters(BaseModel):
    bank: Optional[str] = None
    account: Optional[str] = None
    from_ts: Optional[datetime] = None
    to_ts: Optional[datetime] = None
    min_usd: Optional[float] = None
    max_usd: Optional[float] = None
