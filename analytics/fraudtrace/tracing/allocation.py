"""Ledgers and the three allocation methods (04_ALGORITHMS §2.2).

Every active account has a ledger: a list of lots. A lot is a pile of money whose origin
class we know: suspected (came from the victim) or not suspected (anything else).

When the account sends `amount`, we must decide which lots the money came from. The
transaction record cannot tell us, so each method is an accounting ASSUMPTION:

  PROPORTIONAL     money leaves in the same mix as the balance (every lot shrinks equally)
  FIFO             the oldest lots leave first
  SUSPECTED_FIRST  suspected lots leave first, then the oldest: an upper bound for the victim

If the account sends more than its ledger holds, the extra part cannot be explained by the
known history: it is "unresolved".

This file mirrors benchmark/reference/ref_tracer.py step by step, including its tolerances,
so the production engine reproduces the answer keys exactly.
"""
from dataclasses import dataclass

from fraudtrace.config import AMOUNT_EPS, LOT_DUST_EPS
from fraudtrace.tracing.models import Method


@dataclass
class Lot:
    amount: float
    suspected: bool
    order: int          # arrival order: a smaller number arrived earlier


class Ledger:
    def __init__(self):
        self.lots: list[Lot] = []

    def add(self, amount: float, suspected: bool, order: int) -> None:
        """Add a lot. Zero (or tiny) amounts are not worth a lot of their own."""
        if amount > AMOUNT_EPS:
            self.lots.append(Lot(amount, suspected, order))

    def total(self) -> float:
        return sum(lot.amount for lot in self.lots)

    def suspected_total(self) -> float:
        return sum(lot.amount for lot in self.lots if lot.suspected)

    def withdraw(self, amount: float, method: Method) -> tuple[float, float]:
        """Take `amount` out of the ledger. Returns (attributed, unresolved).

        attributed = the part assumed to be the victim's money (a*)
        unresolved = the part the ledger cannot explain (u)
        """
        total = self.total()
        draw = min(amount, total)           # we can only take what the ledger holds
        unresolved = amount - draw
        if draw <= 0:
            return 0.0, unresolved
        if method == Method.PROPORTIONAL:
            attributed = self._take_proportionally(draw, total)
        elif method == Method.FIFO:
            attributed = self._take_in_order(draw, key=lambda lot: lot.order)
        elif method == Method.SUSPECTED_FIRST:
            attributed = self._take_in_order(draw, key=lambda lot: (not lot.suspected, lot.order))
        else:
            raise ValueError(f"unknown method {method}")
        # Remove lots that are now empty (or dust left over by floating-point arithmetic).
        self.lots = [lot for lot in self.lots if lot.amount > LOT_DUST_EPS]
        return attributed, unresolved

    def _take_proportionally(self, draw: float, total: float) -> float:
        """Every lot gives the same fraction, so the suspected share of the payment equals the
        suspected share of the balance."""
        attributed = draw * self.suspected_total() / total
        fraction = draw / total
        for lot in self.lots:
            lot.amount -= lot.amount * fraction
        return attributed

    def _take_in_order(self, draw: float, key) -> float:
        """Empty the lots one by one in the given priority order; count the suspected part."""
        remaining, attributed = draw, 0.0
        for lot in sorted(self.lots, key=key):
            take = min(lot.amount, remaining)
            lot.amount -= take
            remaining -= take
            if lot.suspected:
                attributed += take
            if remaining <= AMOUNT_EPS:
                break
        return attributed
