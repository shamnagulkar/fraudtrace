"""Where the tracer's events come from (04_ALGORITHMS §2.5, D12).

The rules in 04 §2.4 say: process every transaction in the window in time order. Only
transactions that touch an ACTIVE account can change anything, so instead of scanning all
of them we use a min-heap:

  - when an account becomes active at position p, load its transactions after p (until the
    end of the window) and push them onto the heap;
  - always pop the earliest transaction next.

A transaction between two active accounts is loaded twice (once per account), so we keep a
set of transactions already pushed. Accounts never become inactive, so once an account's
transactions are on the heap, nothing it does later can be missed.

The equivalence test compares this with a source that simply scans every transaction in
the window (tests/full_scan.py). Both must give identical traces.
"""
import heapq

from fraudtrace.tracing.store import Event, TransactionStore


class HeapEventSource:
    def __init__(self, store: TransactionStore, end_min: float):
        self.store = store
        self.end_min = end_min
        self.heap: list[Event] = []
        self.pushed: set[int] = set()

    def activate(self, account: str, ts_min: int, tx_id: int) -> None:
        """Called by the tracer when `account` becomes active at position (ts_min, tx_id)."""
        for event in self.store.events_after(account, ts_min, tx_id, self.end_min):
            if event.tx_id not in self.pushed:
                self.pushed.add(event.tx_id)
                heapq.heappush(self.heap, event)   # Event sorts by (ts_min, tx_id) first

    def next_event(self):
        """The earliest transaction not yet processed, or None when the window is exhausted."""
        return heapq.heappop(self.heap) if self.heap else None
