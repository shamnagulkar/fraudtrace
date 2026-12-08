"""`make seed`: create the simulated complaint cases for the demo (03 §7, D38).

    30 POSITIVE cases  - the simulated victim payment (D38) of 30 laundering attempts, stratified
                         across all 8 typologies (config.SEED_TYPOLOGY_QUOTA), preferring the rule
                         inflow_ge_first, then inflow_largest, then fallback_start.
    10 NEGATIVE controls - ordinary payments: not laundering, not self-transfers, not touching any
                         account of any attempt, with amount (±20%) and time (±24 h) close to a positive.

Ground truth is used ONLY here, to choose the cases. The backend receives nothing but
{sourceTxId, complaintSummary}, with the same neutral wording for positives and controls; the
cases are shuffled so that case numbers reveal nothing. The answer key (which case is which, the
attempt, typology and the D38 rule used) is written ONLY to results/seed_answer_key.json.

Needs the analytics service and the backend running (make run-analytics, make run-backend).
Re-running is safe: the selection is deterministic and the backend skips existing cases.
"""
import json
import random
import urllib.error
import urllib.request
from collections import defaultdict

from fraudtrace import config
from fraudtrace.data.victim_payment import all_victim_payments
from fraudtrace.tracing import store as store_module
from fraudtrace.tracing.timefmt import iso_from_minutes


def select_positives(con) -> list:
    """30 victim payments, per typology quota, best rule first; seeded random order within a rule."""
    typology = dict(con.execute("SELECT attempt_id, typology FROM attempts").fetchall())
    is_self = dict(con.execute(
        "SELECT tx_id, is_self FROM transactions WHERE tx_id IN (SELECT start_tx_id FROM attempts)").fetchall())
    by_typology = defaultdict(list)
    for vp in all_victim_payments(con):
        if vp.rule == "fallback_start" and is_self.get(vp.source_tx_id):
            continue                                  # a self-transfer cannot be traced
        by_typology[typology[vp.attempt_id]].append(vp)

    rng = random.Random(config.SEED_RANDOM_SEED)
    rank = {rule: i for i, rule in enumerate(config.SEED_RULE_PREFERENCE)}
    chosen, used_sources = [], set()
    for typ, quota in config.SEED_TYPOLOGY_QUOTA.items():
        candidates = sorted(by_typology[typ], key=lambda v: v.attempt_id)
        rng.shuffle(candidates)
        candidates.sort(key=lambda v: rank[v.rule])   # stable sort: random order within each rule
        picked = []
        for vp in candidates:
            if len(picked) == quota:
                break
            if vp.source_tx_id not in used_sources:   # two attempts can share a victim payment
                picked.append(vp)
                used_sources.add(vp.source_tx_id)
        if len(picked) < quota:
            raise RuntimeError(f"only {len(picked)} usable attempts of typology {typ}")
        chosen += [(typ, vp) for vp in picked]
    return chosen


def select_negatives(con, positives: list) -> list:
    """One ordinary payment near each of 10 positives (round robin over a seeded shuffle)."""
    rng = random.Random(config.SEED_RANDOM_SEED + 1)
    anchors = [vp for _, vp in positives]
    rng.shuffle(anchors)
    taken = {vp.source_tx_id for vp in anchors}
    negatives = []
    for i in range(config.SEED_NEGATIVES):
        anchor = anchors[i % len(anchors)]
        ts, usd = con.execute("SELECT ts_min, amount_usd FROM transactions WHERE tx_id = ?",
                              [anchor.source_tx_id]).fetchone()
        tol, window = config.SEED_NEG_AMOUNT_TOLERANCE, config.SEED_NEG_TIME_WINDOW_MIN
        # hash(tx_id + seed) gives a fixed pseudo-random order: same result every run
        row = con.execute(f"""
            SELECT t.tx_id FROM transactions t
            WHERE NOT t.is_self AND t.is_laundering = 0
              AND t.ts_min BETWEEN ? AND ? AND t.amount_usd BETWEEN ? AND ?
              AND t.tx_id NOT IN (SELECT unnest(?::BIGINT[]))
              AND t.from_key NOT IN (SELECT a.from_key FROM attempt_transactions x JOIN transactions a USING (tx_id))
              AND t.to_key   NOT IN (SELECT a.to_key   FROM attempt_transactions x JOIN transactions a USING (tx_id))
              AND t.from_key NOT IN (SELECT a.to_key   FROM attempt_transactions x JOIN transactions a USING (tx_id))
              AND t.to_key   NOT IN (SELECT a.from_key FROM attempt_transactions x JOIN transactions a USING (tx_id))
            ORDER BY hash(t.tx_id + {config.SEED_RANDOM_SEED + i}) LIMIT 1""",
            [ts - window, ts + window, usd * (1 - tol), usd * (1 + tol), sorted(taken)]).fetchone()
        if row is None:
            raise RuntimeError(f"no negative control found near tx {anchor.source_tx_id}")
        taken.add(row[0])
        negatives.append((row[0], anchor.source_tx_id))
    return negatives


def complaint_summary(con, tx_id: int) -> str:
    """The same neutral sentence for every case: it must not hint at the answer."""
    ts, from_key, amount, currency = con.execute(
        "SELECT ts_min, from_key, amount_paid, payment_currency FROM transactions WHERE tx_id = ?", [tx_id]).fetchone()
    return (f"Customer reports a transfer of {amount:,.2f} {currency} from account {from_key} on "
            f"{iso_from_minutes(ts).replace('T', ' ')} and asks the bank to trace where the money went.")


def build(con) -> tuple:
    """Returns (payload for the backend, answer-key entries), both in the same shuffled order."""
    positives = select_positives(con)
    negatives = select_negatives(con, positives)
    entries = [{"kind": "POSITIVE", "source_tx_id": vp.source_tx_id, "attempt_id": vp.attempt_id,
                "typology": typ, "victim_payment_rule": vp.rule, "entry_account": vp.entry_account,
                "attempt_start_tx_id": vp.attempt_start_tx_id} for typ, vp in positives]
    entries += [{"kind": "NEGATIVE_CONTROL", "source_tx_id": tx, "paired_with_source_tx_id": anchor}
                for tx, anchor in negatives]
    random.Random(config.SEED_RANDOM_SEED + 2).shuffle(entries)
    payload = [{"sourceTxId": e["source_tx_id"], "complaintSummary": complaint_summary(con, e["source_tx_id"])}
               for e in entries]
    return payload, entries


# ------------------------------------------------------------------------- backend calls
def read_env(path=config.REPO_ROOT / ".env") -> dict:
    """KEY=value lines of .env (values are not shell code, so we do not 'source' the file)."""
    env = {}
    if path.is_file():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip()
    return env


def _post(url: str, body: dict, token: str = None) -> object:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"backend error {e.code} on {url}: {e.read().decode(errors='replace')}") from None
    except urllib.error.URLError as e:
        raise SystemExit(f"backend not reachable at {url} ({e.reason}). Start it with 'make run-backend' "
                         f"(and the analytics service with 'make run-analytics').") from None


def main():
    env = read_env()
    backend = env.get("BACKEND_URL", config.SEED_BACKEND_URL)
    password = env.get("SEED_ADMIN_PASSWORD")
    if not password:
        raise SystemExit("SEED_ADMIN_PASSWORD is missing in .env")
    con = store_module.connect()
    payload, entries = build(con)
    con.close()

    token = _post(f"{backend}/api/auth/login", {"username": "admin", "password": password})["token"]
    results = _post(f"{backend}/api/admin/seed-cases", {"cases": payload}, token)
    refs = {r["sourceTxId"]: r for r in results}
    for e in entries:
        e["case_ref"] = refs[e["source_tx_id"]]["caseRef"]
    created = sum(r["created"] for r in results)

    key = {"note": "ANSWER KEY - evaluation only. Never shown in the UI, never stored in MySQL (03 §7). "
                   "The victim payment is a simulation assumption (D38).",
           "random_seed": config.SEED_RANDOM_SEED, "typology_quota": config.SEED_TYPOLOGY_QUOTA,
           "cases": sorted(entries, key=lambda e: e["case_ref"])}
    config.SEED_ANSWER_KEY.parent.mkdir(parents=True, exist_ok=True)
    config.SEED_ANSWER_KEY.write_text(json.dumps(key, indent=2) + "\n")
    rules = defaultdict(int)
    for e in entries:
        rules[e.get("victim_payment_rule", "negative control")] += 1
    print(f"{len(results)} seed cases ({created} new, {len(results) - created} already there); "
          f"by rule: {dict(rules)}. Answer key: {config.SEED_ANSWER_KEY.relative_to(config.REPO_ROOT)}")


if __name__ == "__main__":
    main()
