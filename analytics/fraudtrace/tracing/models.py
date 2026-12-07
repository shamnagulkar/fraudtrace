"""The tracing contract (02_ARCHITECTURE §6): TraceParams in, TraceResult out.

These pydantic models are the single definition of the JSON that the analytics API returns
and that Spring Boot stores. Ground-truth labels never appear here (FR14).
"""
import json
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from fraudtrace import config


class Method(str, Enum):
    PROPORTIONAL = "PROPORTIONAL"
    FIFO = "FIFO"
    SUSPECTED_FIRST = "SUSPECTED_FIRST"


class OpeningBalanceMode(str, Enum):
    ESTIMATED = "ESTIMATED"
    ZERO = "ZERO"


class EdgeStatus(str, Enum):
    SOURCE = "SOURCE"                                    # the reported transaction
    TRACED = "TRACED"                                    # victim money moved to a traced account
    EXIT_RETURNED_TO_VICTIM = "EXIT_RETURNED_TO_VICTIM"  # D20
    EXIT_HOP_LIMIT = "EXIT_HOP_LIMIT"
    EXIT_BELOW_THRESHOLD = "EXIT_BELOW_THRESHOLD"
    EXIT_SIZE_CAP = "EXIT_SIZE_CAP"


EXIT_STATUSES = (EdgeStatus.EXIT_RETURNED_TO_VICTIM, EdgeStatus.EXIT_HOP_LIMIT,
                 EdgeStatus.EXIT_BELOW_THRESHOLD, EdgeStatus.EXIT_SIZE_CAP)


class TraceParams(BaseModel):
    """Trace parameters. Only basic sanity is checked here; the user-facing bounds
    (window 1–720 h, hop 1–10, max_accounts 10–1000) are enforced by the API layers (D31)."""
    source_tx_id: int
    method: Method = Method(config.TRACE_METHOD)
    window_hours: float = Field(config.TRACE_WINDOW_HOURS, gt=0)
    hop_limit: int = Field(config.TRACE_HOP_LIMIT, ge=1)
    min_follow_usd: Optional[float] = Field(config.TRACE_MIN_FOLLOW_USD, ge=0)
    max_accounts: int = Field(config.TRACE_MAX_ACCOUNTS, ge=1)
    opening_balance_mode: OpeningBalanceMode = OpeningBalanceMode(config.TRACE_OPENING_BALANCE_MODE)


class _Model(BaseModel):
    # Lets us use the field name "from" in JSON while the Python attribute is "from_".
    model_config = ConfigDict(populate_by_name=True)


class SourceTx(_Model):
    tx_id: int
    from_account: str
    to_account: str
    ts: str
    amount_usd: float


class Node(_Model):
    account: str
    bank: Optional[str] = None
    entity_name: Optional[str] = None
    hop: int
    opening_balance_usd: float
    received_attributed_usd: float
    sent_attributed_usd: float
    held_attributed_usd: float
    first_activated_ts: str
    flags: list[str] = []


class OriginalAmounts(_Model):
    amount_paid: float
    payment_currency: str
    amount_received: float
    receiving_currency: str


class TraceEdge(_Model):
    tx_id: int
    from_: str = Field(alias="from")
    to: str
    ts: str
    hop: int
    observed_usd: float
    attributed_usd: float
    unattributed_usd: float
    unresolved_usd: float
    payment_format: Optional[str] = None
    original: Optional[OriginalAmounts] = None
    status: EdgeStatus


class ExitEdge(_Model):
    tx_id: int
    from_: str = Field(alias="from")
    to: str
    ts: str
    hop: int
    observed_usd: float
    attributed_usd: float
    status: EdgeStatus


class Summary(_Model):
    source_amount_usd: float
    held_in_traced_accounts_usd: float
    returned_to_victim_usd: float
    exited_hop_limit_usd: float
    exited_below_threshold_usd: float
    exited_size_cap_usd: float
    conservation_check: str          # PASS | FAIL
    accounts: int
    edges: int
    max_hop_reached: int
    truncated: bool
    runtime_ms: int


class Pattern(_Model):               # filled by pattern detection (M3)
    type: str
    accounts: list[str]
    tx_ids: list[int]
    details: dict = {}
    explanation: str


class Flag(_Model):
    code: str
    account: Optional[str] = None
    tx_id: Optional[int] = None
    message: str


class CompletenessCheck(_Model):
    name: str
    status: str
    detail: Optional[str] = None


class EvidenceCompleteness(_Model):
    checks: list[CompletenessCheck]
    score: str


class TraceResult(_Model):
    engine_version: str
    data_version: str
    params: dict
    source: SourceTx
    nodes: list[Node]
    edges: list[TraceEdge]
    exit_edges: list[ExitEdge]
    summary: Summary
    patterns: list[Pattern] = []
    flags: list[Flag]
    assumptions: list[str]
    evidence_completeness: EvidenceCompleteness

    def to_json(self, include_runtime: bool = True) -> str:
        """JSON with "from" as the field name. Without runtime it is byte-identical for
        identical inputs (NFR4), which the determinism test relies on."""
        data = self.model_dump(mode="json", by_alias=True)
        if not include_runtime:
            data["summary"].pop("runtime_ms")
        return json.dumps(data, sort_keys=True, separators=(",", ":"))


# --- Sensitivity (04 §2.7): POST /trace/sensitivity -> {proportional, fifo, suspected_first, ranges}
class MethodRange(_Model):
    values: dict[str, float]          # method -> value (keys: proportional, fifo, suspected_first)
    min: float
    max: float
    min_methods: list[str]            # every method that gives the min (ties included)
    max_methods: list[str]


class AccountSensitivity(_Model):
    account: str
    traced_by: list[str]              # methods whose trace reached this account
    held: MethodRange                 # held attributed at window end (0 where not reached)


class SensitivityRanges(_Model):
    total_held: MethodRange
    accounts: list[AccountSensitivity]


class SensitivityResult(_Model):
    proportional: TraceResult
    fifo: TraceResult
    suspected_first: TraceResult
    ranges: SensitivityRanges
