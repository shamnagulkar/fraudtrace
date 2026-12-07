"""Unit tests for the three allocation methods (04_ALGORITHMS §2.2)."""
import pytest

from fraudtrace.tracing.allocation import Ledger
from fraudtrace.tracing.models import Method


def report_example() -> Ledger:
    """Stage I Table 9.2 / B02: 10,000 unrelated funds, then 20,000 from the victim."""
    ledger = Ledger()
    ledger.add(10_000, suspected=False, order=1)
    ledger.add(20_000, suspected=True, order=2)
    return ledger


@pytest.mark.parametrize("method, expected", [
    (Method.PROPORTIONAL, 10_000),      # 15,000 x 20,000 / 30,000
    (Method.FIFO, 5_000),               # the older 10,000 leaves first, then 5,000 suspected
    (Method.SUSPECTED_FIRST, 15_000),   # suspected leaves first
])
def test_report_example_sending_15000(method, expected):
    ledger = report_example()
    attributed, unresolved = ledger.withdraw(15_000, method)
    assert attributed == pytest.approx(expected) and unresolved == 0
    assert ledger.total() == pytest.approx(15_000)
    assert ledger.suspected_total() == pytest.approx(20_000 - expected)


@pytest.mark.parametrize("method", list(Method))
def test_sending_more_than_the_ledger_holds_is_unresolved(method):
    ledger = Ledger()
    ledger.add(1_000, suspected=True, order=1)
    attributed, unresolved = ledger.withdraw(1_500, method)
    assert (attributed, unresolved) == (pytest.approx(1_000), pytest.approx(500))
    assert ledger.lots == []


@pytest.mark.parametrize("method", list(Method))
def test_attributed_never_exceeds_suspected_or_amount(method):
    ledger = report_example()
    for amount in (7_000, 7_000, 7_000, 7_000, 7_000):
        before = ledger.suspected_total()
        attributed, _ = ledger.withdraw(amount, method)
        assert 0 <= attributed <= min(amount, before) + 1e-9


def test_empty_ledger_gives_only_unresolved():
    assert Ledger().withdraw(10, Method.FIFO) == (0.0, 10)


def test_zero_amount_lots_are_not_stored():
    ledger = Ledger()
    ledger.add(0.0, suspected=False, order=1)
    assert ledger.lots == []
