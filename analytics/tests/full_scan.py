"""Brute-force event source: the oracle for the event-heap equivalence test (04 §2.5, D12).

It ignores activations and simply yields EVERY non-self transaction in the window, in
(ts_min, tx_id) order, exactly like the chronological scan of Stage I Alg. 9.3. The tracer
skips the ones that touch no active account. If the heap misses or reorders an event that
matters, the two traces differ.
"""
from fraudtrace.tracing.store import Event


class FullScanEventSource:
    # Rows are shared between traces of the same source (the scan is the slow part).
    _cache: dict = {}

    def __init__(self, store, end_min: float):
        self.store = store
        self.end_min = end_min
        self.events = None

    def activate(self, account: str, ts_min: int, tx_id: int) -> None:
        if self.events is None:          # the first activation is v0 at the source position
            self.events = iter(self._scan(ts_min, tx_id))

    def _scan(self, ts_min: int, tx_id: int) -> list:
        key = (id(self.store.con), ts_min, tx_id, self.end_min)
        if key not in self._cache:
            rows = self.store.con.execute("""
                SELECT ts_min, tx_id, from_key, to_key, amount_usd FROM transactions
                WHERE NOT is_self AND ts_min <= ? AND (ts_min > ? OR (ts_min = ? AND tx_id > ?))
                ORDER BY ts_min, tx_id""", [self.end_min, ts_min, ts_min, tx_id]).fetchall()
            self._cache.clear()
            self._cache[key] = [Event(*r) for r in rows]
        return self._cache[key]

    def next_event(self):
        return next(self.events, None)
