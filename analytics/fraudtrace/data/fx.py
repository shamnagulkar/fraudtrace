"""USD exchange rates derived from the dataset itself (03_DATA §5, rule R6, D11).

usd_rate(c) = how many US dollars one unit of currency c is worth, so that
    amount_usd = amount_paid * usd_rate(payment_currency).

1. For rows paying one currency and receiving another, the implied rate is
   r = amount_received / amount_paid for the pair (pay -> recv).
2. Direct rate for c: median r over (c -> USD) rows, or 1 / median r over (USD -> c)
   rows, whichever pair has more observations.
3. No direct pair with USD: chain through other currencies (breadth-first search over
   the pair graph, multiplying medians).
4. Every currency used in the data must get a rate, otherwise the build fails.
"""
from collections import deque

from fraudtrace.config import USD


def pair_medians(con, table: str) -> dict:
    """{(pay, recv): (median_rate, n_obs)} over cross-currency rows of `table`."""
    rows = con.execute(f"""
        SELECT payment_currency, receiving_currency,
               median(amount_received / amount_paid), count(*)
        FROM {table}
        WHERE payment_currency <> receiving_currency
        GROUP BY ALL""").fetchall()
    return {(p, r): (float(m), int(n)) for p, r, m, n in rows}


def compute_usd_rates(currencies, pairs: dict) -> dict:
    """{currency: (usd_rate, n_obs, method)}. Raises ValueError if any currency has no rate."""
    rates = {USD: (1.0, 0, "base currency")}

    # Step 2: direct pair with USD.
    for c in sorted(currencies):
        if c == USD:
            continue
        to_usd = pairs.get((c, USD))      # pay c, receive USD: r is USD per c
        from_usd = pairs.get((USD, c))    # pay USD, receive c: r is c per USD
        n_to = to_usd[1] if to_usd else 0
        n_from = from_usd[1] if from_usd else 0
        if n_to == 0 and n_from == 0:
            continue
        if n_to >= n_from:
            rates[c] = (to_usd[0], n_to, f"median of {c} -> {USD}")
        else:
            rates[c] = (1.0 / from_usd[0], n_from, f"1 / median of {USD} -> {c}")

    # Step 3: chain through other currencies. Edge c -> d carries "d per c".
    per = {}
    for (p, r), (m, n) in pairs.items():
        per.setdefault(p, {})[r] = (m, n)
        per.setdefault(r, {}).setdefault(p, (1.0 / m, n))  # inverse only if no direct row
    for c in sorted(currencies):
        if c in rates:
            continue
        # Breadth-first search from c until we reach a currency with a direct rate.
        queue, seen = deque([(c, 1.0, [c], None)]), {c}
        while queue:
            cur, factor, path, min_n = queue.popleft()
            if cur in rates and cur != c and "via" not in rates[cur][2]:
                rates[c] = (factor * rates[cur][0], min_n, "chained via " + " -> ".join(path))
                break
            for nxt, (m, n) in sorted(per.get(cur, {}).items()):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append((nxt, factor * m, path + [nxt], n if min_n is None else min(min_n, n)))

    missing = sorted(set(currencies) - set(rates))
    if missing:
        raise ValueError(f"No USD rate could be derived for: {missing}")
    return {c: rates[c] for c in sorted(currencies)}


def build_fx_table(con, source_table: str) -> dict:
    """Create table fx_rates from `source_table` (typed amounts) and return the rates."""
    currencies = [r[0] for r in con.execute(f"""
        SELECT payment_currency FROM {source_table}
        UNION SELECT receiving_currency FROM {source_table}""").fetchall()]
    rates = compute_usd_rates(currencies, pair_medians(con, source_table))
    con.execute("""CREATE TABLE fx_rates (currency VARCHAR PRIMARY KEY, usd_rate DOUBLE NOT NULL,
                                          n_obs INTEGER NOT NULL, method VARCHAR NOT NULL)""")
    con.executemany("INSERT INTO fx_rates VALUES (?, ?, ?, ?)",
                    [(c, r, n, m) for c, (r, n, m) in rates.items()])
    return rates
