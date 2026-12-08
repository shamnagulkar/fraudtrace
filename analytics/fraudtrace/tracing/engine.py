"""The tracing engine (04_ALGORITHMS §2.4). The exact semantics are those of the reference
tracer benchmark/reference/ref_tracer.py; the benchmark tests check that they agree.

Patterns (M3) are detected afterwards on the traced edges (patterns/detect.py).

Story of one trace
  1. The victim V paid a0 to account v0 (the source transaction e0). v0 becomes ACTIVE with a
     ledger holding its opening balance (not suspected) and a0 (suspected).
  2. Events = later transactions in the window, in time order. For each event x -> y:
       - if neither x nor y is active, it cannot involve victim money: skip it;
       - if x is active, withdraw the amount from x's ledger with the chosen method; this tells
         us the attributed part a* (victim money) and the unresolved part u;
       - if a* > 0, decide where the victim money goes (route):
           y already active          -> TRACED (money stays inside the traced set)
           y is the victim           -> EXIT_RETURNED_TO_VICTIM (D20)
           x is at the hop limit     -> EXIT_HOP_LIMIT
           a* below follow threshold -> EXIT_BELOW_THRESHOLD
           size cap reached          -> EXIT_SIZE_CAP (trace marked truncated)
           otherwise                 -> activate y, TRACED
       - if y is active, credit its ledger: a* as suspected (if TRACED) and the rest as not
         suspected. The rest includes u: y really received it (D28).
  3. At the end of the window: what each account still holds as suspected lots is its
     "held attributed" amount. Money conservation must hold:
         a0 = held + returned to victim + hop-limit exits + below-threshold exits + size-cap exits
"""
import itertools
import time
from collections import defaultdict

from fraudtrace import config
from fraudtrace.patterns.detect import PatternEdge, detect_patterns
from fraudtrace.tracing.allocation import Ledger
from fraudtrace.tracing.events import HeapEventSource
from fraudtrace.tracing.models import (EXIT_STATUSES, CompletenessCheck, EdgeStatus, EvidenceCompleteness,
                                       ExitEdge, Flag, Method, Node, OpeningBalanceMode, OriginalAmounts,
                                       SourceTx, Summary, TraceEdge, TraceParams, TraceResult)
from fraudtrace.tracing.store import Event, TransactionStore
from fraudtrace.tracing.timefmt import iso_from_minutes

# Why a shortfall happens on this data (D39): the dataset starts on 1 Sep 2022.
SHORTFALL_REASON = ("Its balance before 1 Sep 2022 is not in the dataset, "
                    "so money it held earlier cannot be seen.")

METHOD_ASSUMPTIONS = {
    Method.PROPORTIONAL: "Proportional: money leaves an account in the same mix as its balance (the neutral middle estimate).",
    Method.FIFO: "FIFO: the oldest money in an account leaves first.",
    Method.SUSPECTED_FIRST: "Suspected-first: victim money leaves first; an upper bound for the victim.",
}


def trace(store: TransactionStore, params: TraceParams, event_source_factory=HeapEventSource) -> TraceResult:
    """Run one trace. `event_source_factory(store, end_min)` decides where events come from:
    the event heap in production, a full scan in the equivalence test."""
    return Tracer(store, params, event_source_factory).run()


def resolve_follow_threshold(params: TraceParams, source_amount: float) -> float:
    """min_follow_usd, or by default max(1 USD, 0.1% of the source amount) (04 §2.1)."""
    if params.min_follow_usd is not None:
        return params.min_follow_usd
    return max(config.TRACE_MIN_FOLLOW_FLOOR_USD, config.TRACE_MIN_FOLLOW_FRACTION * source_amount)


class Tracer:
    def __init__(self, store: TransactionStore, params: TraceParams, event_source_factory):
        self.store = store
        self.params = params
        self.source: Event = store.source(params.source_tx_id)
        self.victim = self.source.sender            # never activated (D20)
        self.a0 = self.source.amount
        self.follow_threshold = resolve_follow_threshold(params, self.a0)
        self.window_end = self.source.ts_min + params.window_hours * 60
        self.events = event_source_factory(store, self.window_end)

        # Per active account. An account is active exactly when it is a key of `hop`.
        self.hop: dict[str, int] = {}
        self.ledgers: dict[str, Ledger] = {}
        self.opening: dict[str, float] = {}
        self.activated_at: dict[str, int] = {}      # ts_min of activation
        self.received = defaultdict(float)          # attributed amount received
        self.sent = defaultdict(float)              # attributed amount sent (traced or exited)
        self.node_flags: dict[str, list[str]] = defaultdict(list)

        self.edges: list[dict] = []                 # SOURCE and TRACED edges, in event order
        self.exit_edges: list[dict] = []
        self.exited = {status: 0.0 for status in EXIT_STATUSES}
        self.flags: list[Flag] = []
        self.truncated = False
        self._lot_order = itertools.count(1)        # arrival order of lots across all ledgers

    # ---------------------------------------------------------------- main loop
    def run(self) -> TraceResult:
        started = time.perf_counter()
        self._start_with_source()
        while (event := self.events.next_event()) is not None:
            self._process(event)
        result = self._build_result()
        # Runtime covers the whole trace, including pattern detection and the result lookups.
        result.summary.runtime_ms = int((time.perf_counter() - started) * 1000)
        return result

    def _start_with_source(self) -> None:
        """Step 1: activate v0 (opening lot first, it is older) and give it the victim's a0."""
        e0 = self.source
        self._activate(e0.receiver, e0, hop=1)
        self._credit(e0.receiver, self.a0, suspected=True)
        self.received[e0.receiver] += self.a0
        self._record_edge(e0, EdgeStatus.SOURCE, attributed=self.a0, unresolved=0.0, hop=1)

    def _process(self, event: Event) -> None:
        """Step 2 for one event x -> y."""
        x, y, amount = event.sender, event.receiver, event.amount
        x_active, y_active = x in self.hop, y in self.hop
        if not x_active and not y_active:
            return                                  # cannot involve victim money
        attributed, unresolved = 0.0, 0.0
        if x_active:
            attributed, unresolved = self.ledgers[x].withdraw(amount, self.params.method)

        status = None
        if attributed > config.AMOUNT_EPS:
            edge_hop = self.hop[x] + 1              # hop of x before anything changes
            status = self._route(event, attributed, y_active)
            self.sent[x] += attributed
            self._record_edge(event, status, attributed, unresolved, edge_hop)
            if unresolved > 0:
                self._flag("UNEXPLAINED_SHORTFALL", x, event.tx_id,
                           f"Account sent {unresolved:,.2f} USD more than its known balance. {SHORTFALL_REASON}")

        if y in self.hop:                           # y may have just been activated by _route
            if status == EdgeStatus.TRACED:
                self._credit(y, attributed, suspected=True)
                self.received[y] += attributed
            self._credit(y, amount - attributed, suspected=False)   # includes u (D28)

    def _route(self, event: Event, attributed: float, y_active: bool) -> EdgeStatus:
        """Decide where victim money sent from an active x to y goes (the order matters)."""
        x, y = event.sender, event.receiver
        if y_active:
            self.hop[y] = min(self.hop[y], self.hop[x] + 1)     # money stays inside the trace
            return EdgeStatus.TRACED
        if y == self.victim:
            return self._exit(EdgeStatus.EXIT_RETURNED_TO_VICTIM, attributed)
        if self.hop[x] >= self.params.hop_limit:
            self._node_flag(x, "HOP_LIMIT_REACHED")
            return self._exit(EdgeStatus.EXIT_HOP_LIMIT, attributed)
        if attributed < self.follow_threshold:
            return self._exit(EdgeStatus.EXIT_BELOW_THRESHOLD, attributed)
        if len(self.hop) >= self.params.max_accounts:
            self.truncated = True
            self._node_flag(x, "SIZE_CAP_REACHED")
            return self._exit(EdgeStatus.EXIT_SIZE_CAP, attributed)
        self._activate(y, event, hop=self.hop[x] + 1)
        return EdgeStatus.TRACED

    # ---------------------------------------------------------------- helpers
    def _activate(self, account: str, event: Event, hop: int) -> None:
        """Make `account` active at the position of `event`: opening lot, hop, load its events."""
        if self.params.opening_balance_mode == OpeningBalanceMode.ESTIMATED:
            opening = self.store.opening_balance(account, event.ts_min, event.tx_id)
            self._node_flag(account, "OPENING_BALANCE_ESTIMATED")
        else:
            opening = 0.0
        self.hop[account] = hop
        self.ledgers[account] = Ledger()
        self.opening[account] = opening
        self.activated_at[account] = event.ts_min
        self._credit(account, opening, suspected=False)
        busy = self.store.activity_count(account, self.source.ts_min, self.window_end)
        if busy > config.HIGH_ACTIVITY_TX_COUNT:
            self._node_flag(account, "HIGH_ACTIVITY_ACCOUNT")
        self.events.activate(account, event.ts_min, event.tx_id)

    def _credit(self, account: str, amount: float, suspected: bool) -> None:
        self.ledgers[account].add(amount, suspected, next(self._lot_order))

    def _exit(self, status: EdgeStatus, attributed: float) -> EdgeStatus:
        self.exited[status] += attributed
        return status

    def _record_edge(self, event: Event, status: EdgeStatus, attributed: float, unresolved: float, hop: int) -> None:
        edge = {"tx_id": event.tx_id, "from": event.sender, "to": event.receiver, "ts_min": event.ts_min,
                "hop": hop, "observed": event.amount, "attributed": attributed, "unresolved": unresolved,
                "unattributed": event.amount - attributed - unresolved, "status": status}
        (self.exit_edges if status in EXIT_STATUSES else self.edges).append(edge)

    def _node_flag(self, account: str, code: str) -> None:
        if code not in self.node_flags[account]:
            self.node_flags[account].append(code)

    def _flag(self, code: str, account: str, tx_id: int, message: str) -> None:
        self._node_flag(account, code)
        self.flags.append(Flag(code=code, account=account, tx_id=tx_id, message=message))

    # ---------------------------------------------------------------- step 3: the result
    def held(self) -> dict:
        """Suspected money each active account still holds at the end of the window."""
        return {acct: ledger.suspected_total() for acct, ledger in self.ledgers.items()}

    def _build_result(self) -> TraceResult:
        held = self.held()
        held_total = sum(held.values())
        exits_total = sum(self.exited.values())
        conservation_ok = abs(held_total + exits_total - self.a0) <= config.CONSERVATION_REL_TOL * self.a0
        patterns = self._patterns()
        for code in ("HOP_LIMIT_REACHED", "SIZE_CAP_REACHED"):
            for acct in [a for a, codes in self.node_flags.items() if code in codes]:
                self.flags.append(Flag(code=code, account=acct, message=_FLAG_TEXT[code]))

        tx_info = self.store.transaction_details([e["tx_id"] for e in self.edges])
        acct_info = self.store.account_details(list(self.hop))
        nodes = [self._node(acct, held[acct], acct_info.get(acct)) for acct in self.hop]   # activation order
        e0 = self.source
        return TraceResult(
            engine_version=config.ENGINE_VERSION,
            data_version=self.store.data_version(),
            params=self._resolved_params(),
            source=SourceTx(tx_id=e0.tx_id, from_account=e0.sender, to_account=e0.receiver,
                            ts=iso_from_minutes(e0.ts_min), amount_usd=self.a0),
            nodes=nodes,
            edges=[self._trace_edge(e, tx_info.get(e["tx_id"])) for e in self.edges],
            exit_edges=[ExitEdge(tx_id=e["tx_id"], from_=e["from"], to=e["to"], ts=iso_from_minutes(e["ts_min"]),
                                 hop=e["hop"], observed_usd=e["observed"], attributed_usd=e["attributed"],
                                 status=e["status"]) for e in self.exit_edges],
            summary=Summary(
                source_amount_usd=self.a0, held_in_traced_accounts_usd=held_total,
                returned_to_victim_usd=self.exited[EdgeStatus.EXIT_RETURNED_TO_VICTIM],
                exited_hop_limit_usd=self.exited[EdgeStatus.EXIT_HOP_LIMIT],
                exited_below_threshold_usd=self.exited[EdgeStatus.EXIT_BELOW_THRESHOLD],
                exited_size_cap_usd=self.exited[EdgeStatus.EXIT_SIZE_CAP],
                conservation_check="PASS" if conservation_ok else "FAIL",
                accounts=len(nodes), edges=len(self.edges), max_hop_reached=max(self.hop.values()),
                truncated=self.truncated, runtime_ms=0),
            patterns=patterns,
            flags=self.flags,
            assumptions=self._assumptions(),
            evidence_completeness=self._evidence_completeness(),
        )

    def _patterns(self) -> list:
        """Patterns on the SOURCE and TRACED edges only (D24). They never change amounts."""
        edges = [PatternEdge(e["tx_id"], e["from"], e["to"], e["ts_min"], e["attributed"]) for e in self.edges]
        patterns, flags = detect_patterns(edges, max_route_len=self.params.hop_limit)
        for f in flags:
            self._node_flag(f.account, f.code)
            self.flags.append(f)
        return patterns

    def _node(self, acct: str, held: float, info) -> Node:
        bank, entity = info if info else (None, None)
        return Node(account=acct, bank=bank, entity_name=entity, hop=self.hop[acct],
                    opening_balance_usd=self.opening[acct], received_attributed_usd=self.received[acct],
                    sent_attributed_usd=self.sent[acct], held_attributed_usd=held,
                    first_activated_ts=iso_from_minutes(self.activated_at[acct]), flags=list(self.node_flags[acct]))

    @staticmethod
    def _trace_edge(e: dict, info) -> TraceEdge:
        fmt, original = None, None
        if info:
            fmt = info[0]
            original = OriginalAmounts(amount_paid=info[1], payment_currency=info[2],
                                       amount_received=info[3], receiving_currency=info[4])
        return TraceEdge(tx_id=e["tx_id"], from_=e["from"], to=e["to"], ts=iso_from_minutes(e["ts_min"]),
                         hop=e["hop"], observed_usd=e["observed"], attributed_usd=e["attributed"],
                         unattributed_usd=e["unattributed"], unresolved_usd=e["unresolved"],
                         payment_format=fmt, original=original, status=e["status"])

    def _resolved_params(self) -> dict:
        p = self.params.model_dump(mode="json")
        p["min_follow_usd"] = self.follow_threshold
        return p

    def _assumptions(self) -> list:
        p = self.params
        opening = ("Opening balance: estimated lower bound = max(0, money received − money sent since 1 Sep 2022), "
                   "assuming a zero balance at the start of the data."
                   if p.opening_balance_mode == OpeningBalanceMode.ESTIMATED
                   else "Opening balance: assumed zero for every account (most victim-favourable assumption).")
        return [
            f"Allocation method: {METHOD_ASSUMPTIONS[p.method]}",
            opening,
            "Currency converted to USD at dataset-derived median rates.",
            f"Window {p.window_hours:g} h, hop limit {p.hop_limit}, follow threshold {self.follow_threshold:,.2f} USD, "
            f"at most {p.max_accounts} accounts.",
            "Transactions in the same minute are ordered by transaction ID (the data has minute resolution only).",
            "Money sent back to the victim is counted as returned, not traced further.",
            "Balances before 1 Sep 2022 are not in the dataset: money an account held before then cannot be seen. "
            "A transfer larger than the known balance is recorded as unresolved and flagged UNEXPLAINED_SHORTFALL.",
        ]

    def _risk_check(self) -> CompletenessCheck:
        """Are risk scores stored for every SOURCE/TRACED transaction? (Shown only; never used in tracing.)"""
        coverage = self.store.risk_score_coverage(e["tx_id"] for e in self.edges)
        if coverage is None:
            return CompletenessCheck(name="Risk scores available", status="NOT_AVAILABLE",
                                     detail="The risk model has not been trained (make train).")
        scored, version = coverage
        if scored == len(self.edges):
            return CompletenessCheck(name="Risk scores available", status="YES",
                                     detail=f"All {scored} traced transactions scored by {version}.")
        return CompletenessCheck(name="Risk scores available", status="NO",
                                 detail=f"{len(self.edges) - scored} of {len(self.edges)} traced transactions have no score.")

    def _evidence_completeness(self) -> EvidenceCompleteness:
        """Descriptive checklist (Stage I §9.6): how much of the expected evidence is present.
        It is not a probability of fraud. ESTIMATED counts as present (02 §6 example: 3/5)."""
        shortfalls = [f for f in self.flags if f.code == "UNEXPLAINED_SHORTFALL"]
        if shortfalls:
            balances = CompletenessCheck(name="Opening balances known", status="NO",
                                         detail=f"{len(shortfalls)} transfer(s) exceeded the known balance (history missing).")
        elif self.params.opening_balance_mode == OpeningBalanceMode.ESTIMATED:
            balances = CompletenessCheck(name="Opening balances known", status="ESTIMATED")
        else:
            balances = CompletenessCheck(name="Opening balances known", status="ASSUMED_ZERO")
        not_followed = sum(self.exited[s] for s in EXIT_STATUSES if s != EdgeStatus.EXIT_RETURNED_TO_VICTIM)
        followed = CompletenessCheck(
            name="All suspected funds followed to window end", status="NO" if not_followed > 0 else "YES",
            detail=f"{not_followed:,.2f} USD left the trace at the hop limit, threshold or size cap." if not_followed > 0 else None)
        checks = [
            balances,
            CompletenessCheck(name="Trace complete (no size cap)", status="NO" if self.truncated else "YES"),
            followed,
            self._risk_check(),
            CompletenessCheck(name="Victim-supplied message", status="NOT_AVAILABLE"),
        ]
        present = sum(c.status in ("YES", "ESTIMATED") for c in checks)
        return EvidenceCompleteness(checks=checks, score=f"{present}/{len(checks)}")


_FLAG_TEXT = {
    "HOP_LIMIT_REACHED": "Suspected funds left this account at the hop limit and were not followed further.",
    "SIZE_CAP_REACHED": "Suspected funds left this account because the trace reached its account limit.",
}
