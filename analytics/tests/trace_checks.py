"""Checks that must hold on EVERY trace (04 §2.6), shared by the benchmark and real-data tests."""
from fraudtrace.tracing.models import EXIT_STATUSES, EdgeStatus, TraceResult

TOL = 1e-6


def assert_invariants(result: TraceResult, abs_tol: float = None) -> None:
    s = result.summary
    a0 = s.source_amount_usd
    tol = abs_tol if abs_tol is not None else TOL * a0

    # Conservation: a0 = held + returned + hop-limit + below-threshold + size-cap exits.
    held = sum(n.held_attributed_usd for n in result.nodes)
    exits = (s.returned_to_victim_usd + s.exited_hop_limit_usd + s.exited_below_threshold_usd
             + s.exited_size_cap_usd)
    assert abs(held + exits - a0) <= tol, f"conservation: {held} + {exits} != {a0}"
    assert s.conservation_check == "PASS"
    assert abs(s.held_in_traced_accounts_usd - held) <= tol

    # Every edge: 0 <= a* <= observed and a* + unattributed + unresolved = observed.
    for e in result.edges:
        assert -TOL <= e.attributed_usd <= e.observed_usd + TOL, e
        assert e.unresolved_usd >= 0 and e.unattributed_usd >= -tol, e
        assert abs(e.attributed_usd + e.unattributed_usd + e.unresolved_usd - e.observed_usd) <= tol, e
        assert e.status in (EdgeStatus.SOURCE, EdgeStatus.TRACED)
    for e in result.exit_edges:
        assert 0 < e.attributed_usd <= e.observed_usd + TOL and e.status in EXIT_STATUSES, e

    # Each exit bucket equals the sum of its exit edges.
    for status, total in ((EdgeStatus.EXIT_RETURNED_TO_VICTIM, s.returned_to_victim_usd),
                          (EdgeStatus.EXIT_HOP_LIMIT, s.exited_hop_limit_usd),
                          (EdgeStatus.EXIT_BELOW_THRESHOLD, s.exited_below_threshold_usd),
                          (EdgeStatus.EXIT_SIZE_CAP, s.exited_size_cap_usd)):
        assert abs(sum(e.attributed_usd for e in result.exit_edges if e.status == status) - total) <= tol

    # Stage I §9.5.2 (D32): attributed money leaving an account <= suspected money it received.
    for n in result.nodes:
        assert n.sent_attributed_usd <= n.received_attributed_usd + tol, n
        assert n.held_attributed_usd >= -tol, n

    # The victim account is never activated (D20); traced edges never go back in time.
    assert result.source.from_account not in {n.account for n in result.nodes}
    assert all(e.ts >= result.source.ts for e in result.edges)
    assert s.truncated == (s.exited_size_cap_usd > 0)
