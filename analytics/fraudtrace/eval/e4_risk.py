"""E4 Risk model (06 §2) on the test days 9-10 Sep.

Models: the rule baseline, logistic regression (B features), XGBoost A (with payment format),
XGBoost B (no payment format, DEPLOYED) and B2 (B without sender_account_age_min, D43).
No tuning happens here. B is the saved model from `make train`. A and B2 are re-fitted with the
parameters `make train` chose on the VALIDATION days (results/risk_metrics.json, grid_*); training is
deterministic, so their test metrics must equal the ones `make train` reported (checked below).

Outputs: metrics table, PR curves, global SHAP bar charts (B, and A to show the payment-format
signal), the two artefact comparisons (A vs B: ACH; B vs B2: time since the account first appears
in the data), and 3 example explanations (highest-, middle- and lowest-scored laundering transaction).
"""
import json
import time

import matplotlib.pyplot as plt
import numpy as np
import xgboost as xgb
from sklearn.metrics import precision_recall_curve

from fraudtrace import config
from fraudtrace.eval.common import SYNTHETIC, data_version, save_chart, short_version, write_json, write_table
from fraudtrace.risk import explain as explain_mod
from fraudtrace.risk.features import FEATURES_A, FEATURES_B, FEATURES_B2, FORMAT_FEATURES, PAYMENT_FORMATS
from fraudtrace.risk.train import fit_logistic, load_labelled, metrics, rule_score, split, tc6
from fraudtrace.tracing import store as store_mod

NAMES = {"rule": "Rule baseline (new payee AND amount > 3x mean)", "logreg": "Logistic regression (B features)",
         "A": "XGBoost A (with payment format)", "B": "XGBoost B (no payment format, DEPLOYED)",
         "B2": "XGBoost B2 (B without sender_account_age_min)"}
SHAP_SAMPLE = 20_000
REPRO_TOL = 1e-4


def chosen_params(stored: dict, grid: str) -> dict:
    """The grid point `make train` chose on the validation days (first with the best validation PR-AUC)."""
    best = max(stored[grid], key=lambda g: g["valid_pr_auc"])
    return {k: best[k] for k in config.RISK_GRID}


def refit(train, valid, features: list, params: dict):
    """The same fit as risk/train.fit_xgboost, for ONE parameter set (early stopping on validation)."""
    pos = float(train.y.sum())
    model = xgb.XGBClassifier(tree_method="hist", n_estimators=config.RISK_MAX_TREES,
                              early_stopping_rounds=config.RISK_EARLY_STOPPING, eval_metric="aucpr",
                              scale_pos_weight=(len(train) - pos) / pos, n_jobs=config.RISK_THREADS,
                              random_state=config.RISK_SEED, **params)
    return model.fit(train[features], train.y, eval_set=[(valid[features], valid.y)], verbose=False)


def mean_abs_contrib(booster, X, features: list) -> np.ndarray:
    """Global importance = mean |SHAP| per feature (TreeSHAP via XGBoost's pred_contribs)."""
    contrib = booster.predict(xgb.DMatrix(X, feature_names=features), pred_contribs=True)[:, :-1]   # last = bias
    return np.abs(contrib).mean(axis=0)


def run(con=None) -> dict:
    t0 = time.perf_counter()
    con = con or store_mod.connect()
    version = data_version(con)
    v = short_version(version)
    stored = json.loads((config.RESULTS_DIR / "risk_metrics.json").read_text())
    df = load_labelled(con)
    train, valid, test = split(df)

    deployed = explain_mod.RiskModel.load(con)
    scores = {"rule": rule_score(test)}
    logreg = fit_logistic(train, FEATURES_B)
    scores["logreg"] = logreg.predict_proba(test[FEATURES_B].to_numpy())[:, 1]
    model_a = refit(train, valid, FEATURES_A, chosen_params(stored, "grid_A"))
    scores["A"] = model_a.predict_proba(test[FEATURES_A])[:, 1]
    margins_b = deployed.margins(test[FEATURES_B].to_numpy(dtype=np.float32)).astype(np.float64)
    scores["B"] = 1.0 / (1.0 + np.exp(-margins_b))
    model_b2 = refit(train, valid, FEATURES_B2, chosen_params(stored, "grid_B2"))
    scores["B2"] = model_b2.predict_proba(test[FEATURES_B2])[:, 1]

    results = {k: metrics(test, s) for k, s in scores.items()}
    repro = {k: {"eval_pr_auc": results[k]["pr_auc"], "make_train_pr_auc": stored["test_metrics"][NAMES[k]]["pr_auc"],
                 "same": abs(results[k]["pr_auc"] - stored["test_metrics"][NAMES[k]]["pr_auc"]) <= REPRO_TOL}
             for k in NAMES}

    rows = [{"model": NAMES[k], **results[k]} for k in ["rule", "logreg", "A", "B", "B2"]]
    n, pos = results["B"]["n"], results["B"]["positives"]
    write_table("e4_risk_metrics", rows,
                ["model", "pr_auc", "roc_auc", "precision_top_0.5%", "recall_top_0.5%", "precision_top_1.0%",
                 "recall_top_1.0%", "precision_at_100_day_9", "precision_at_100_day_10"],
                ["E4 Transaction risk models on the test days 9–10 Sep",
                 f"{n:,} non-self test transactions, {pos:,} labelled laundering ({pos / n:.3%}); train 1–6 Sep, "
                 "validation 7–8 Sep (early stopping and grid choice), test used once",
                 "XGBoost: tree_method hist, scale_pos_weight = negatives/positives, early stopping 50 on validation "
                 f"PR-AUC; chosen parameters A {chosen_params(stored, 'grid_A')}, B {stored.get('model_version')}, "
                 f"B2 {chosen_params(stored, 'grid_B2')}",
                 "precision_at_100: precision among the 100 highest scores of each test day (an investigator's daily queue)",
                 SYNTHETIC, f"Data version {v}…"], digits=4)

    # ---- the artefacts
    lab = df[df.day.between(*config.RISK_TRAIN_DAYS)]
    fmt_rows = []
    for f, col in zip(PAYMENT_FORMATS, FORMAT_FEATURES):
        g = lab[lab[col] == 1]
        fmt_rows.append({"payment_format": f, "transactions": len(g), "laundering": int(g.y.sum()),
                         "share_of_all_laundering": float(g.y.sum() / lab.y.sum()),
                         "laundering_rate": float(g.y.mean()) if len(g) else None})
    write_table("e4_payment_format_artefact", fmt_rows,
                ["payment_format", "transactions", "laundering", "share_of_all_laundering", "laundering_rate"],
                ["E4 Laundering by payment format (training days 1–6 Sep): the ACH artefact",
                 f"{len(lab):,} non-self transactions, {int(lab.y.sum()):,} laundering",
                 "Most laundering is ACH because of how the simulator generates it; a real bank would not see this. "
                 "That is why B (no payment format) is deployed and A is only a comparison",
                 SYNTHETIC, f"Data version {v}…"], digits=4)
    age = test.assign(age_days=test.sender_account_age_min / 1440)
    age_rows = [{"group": name, "transactions": len(g), "median_days_since_first_seen": float(g.age_days.median()),
                 "share_first_seen_within_1_day": float((g.age_days < 1).mean()),
                 "share_first_transaction": float((g.sender_account_age_min == 0).mean())}
                for name, g in [("laundering", age[age.y == 1]), ("not laundering", age[age.y == 0])]]
    write_table("e4_account_age_artefact", age_rows,
                ["group", "transactions", "median_days_since_first_seen", "share_first_seen_within_1_day",
                 "share_first_transaction"],
                ["E4 Time since the sender first appears in the data (test days): the B vs B2 artefact (D43)",
                 f"{len(test):,} test transactions",
                 "sender_account_age_min counts from the sender's first transaction IN THIS DATASET (which starts 1 Sep "
                 "2022), not the account's real age",
                 SYNTHETIC, f"Data version {v}…"], digits=3)

    # ---- SHAP
    sample = test.sample(n=min(SHAP_SAMPLE, len(test)), random_state=config.RISK_SEED)
    shap_b, _ = deployed.shap_values(sample[FEATURES_B].to_numpy(dtype=np.float32))
    imp_b = np.abs(shap_b).mean(axis=0)
    imp_a = mean_abs_contrib(model_a.get_booster(), sample[FEATURES_A].to_numpy(dtype=np.float32), FEATURES_A)
    shap_rows = [{"feature": f, "mean_abs_shap_B": float(imp_b[FEATURES_B.index(f)]) if f in FEATURES_B else None,
                  "mean_abs_shap_A": float(imp_a[i])} for i, f in enumerate(FEATURES_A)]
    shap_rows.sort(key=lambda r: -(r["mean_abs_shap_B"] if r["mean_abs_shap_B"] is not None else r["mean_abs_shap_A"]))
    write_table("e4_shap_global", shap_rows, ["feature", "mean_abs_shap_B", "mean_abs_shap_A"],
                ["E4 Global SHAP importance (mean |SHAP|, log-odds), B (deployed) and A (with payment format)",
                 f"{len(sample):,} random test transactions (seed {config.RISK_SEED}); TreeSHAP",
                 SYNTHETIC, f"Data version {v}…"], digits=4)

    # ---- examples (not cherry-picked: highest, middle and lowest scored laundering transaction)
    laund = test.assign(score=scores["B"])[test.y == 1].sort_values(["score", "tx_id"], ascending=[False, True])
    picks = [int(laund.iloc[0].tx_id), int(laund.iloc[len(laund) // 2].tx_id), int(laund.iloc[-1].tx_id)]
    examples = explain_mod.explain(con, deployed, picks)
    ex_rows = [{"which": which, "tx_id": e["tx_id"], "score": e["score"],
                "reasons": " / ".join(r["text"] for r in e["top_reasons"])}
               for which, e in zip(["highest-scored", "middle", "lowest-scored"], examples)]
    write_table("e4_examples", ex_rows, ["which", "tx_id", "score", "reasons"],
                ["E4 Three example explanations (model B) for laundering transactions of the test days",
                 "Chosen by rank, not by hand: the highest-, the middle- and the lowest-scored laundering transaction",
                 "Reasons = the top 3 positive SHAP contributions, written as sentences (04 §4)",
                 SYNTHETIC, f"Data version {v}…"])

    charts(test, scores, shap_rows, imp_b, v)
    summary = {"data_version": version, "test_transactions": n, "test_positives": pos,
               "metrics": {NAMES[k]: results[k] for k in NAMES}, "reproduces_make_train": repro,
               "tc6": tc6(test, scores["B"]), "payment_format": fmt_rows, "account_age": age_rows,
               "runtime_s": round(time.perf_counter() - t0, 1)}
    write_json("e4_summary", summary)
    if not all(r["same"] for r in repro.values()):
        raise RuntimeError(f"E4 does not reproduce make train's test metrics: {repro}")
    return summary


def charts(test, scores, shap_rows, imp_b, v):
    foot = f"{SYNTHETIC} Test days 9–10 Sep. Data {v}."
    fig, ax = plt.subplots(figsize=(7, 5))
    colours = {"rule": "#94a3b8", "logreg": "#a855f7", "A": "#e8710a", "B": "#2557c7", "B2": "#0f9d58"}
    for k in ["A", "B", "B2", "logreg", "rule"]:
        p, r, _ = precision_recall_curve(test.y, scores[k])
        ax.plot(r, p, label=NAMES[k], color=colours[k], lw=2 if k == "B" else 1.2)
    ax.axhline(test.y.mean(), color="#cbd5e1", ls="--", lw=1, label=f"base rate {test.y.mean():.4f}")
    ax.set_xlabel("recall")
    ax.set_ylabel("precision")
    ax.set_yscale("log")
    ax.set_title("E4 Precision–recall on the test days (log scale)")
    ax.legend(fontsize=7)
    save_chart(fig, "e4_pr_curves", foot)

    rows_b = sorted([r for r in shap_rows if r["mean_abs_shap_B"] is not None], key=lambda r: r["mean_abs_shap_B"])
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh([r["feature"] for r in rows_b], [r["mean_abs_shap_B"] for r in rows_b], color="#2557c7")
    ax.set_xlabel("mean |SHAP| (log-odds)")
    ax.set_title("E4 Global SHAP importance, model B (deployed)")
    save_chart(fig, "e4_shap_global_B", foot)

    rows_a = sorted(shap_rows, key=lambda r: r["mean_abs_shap_A"])
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.barh([r["feature"] for r in rows_a], [r["mean_abs_shap_A"] for r in rows_a],
            color=["#e8710a" if r["feature"] in FORMAT_FEATURES else "#94a3b8" for r in rows_a])
    ax.set_xlabel("mean |SHAP| (log-odds)")
    ax.set_title("E4 Global SHAP, model A\n(orange = payment format: the ACH artefact)", fontsize=10)
    save_chart(fig, "e4_shap_global_A", foot)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, default=str))
