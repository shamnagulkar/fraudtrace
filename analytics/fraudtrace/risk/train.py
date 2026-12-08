"""`make train`: features -> 4 models -> test metrics -> leakage guard -> scores (milestone M5).

Steps
  1. Build tx_features in DuckDB (risk/features.py: strictly earlier, non-self transactions).
  2. Split by time (R5): train 1-6 Sep, validation 7-8 Sep, test 9-10 Sep. Label = is_laundering.
  3. Fit: XGBoost variant A (with payment format), XGBoost variant B (without; DEPLOYED),
     XGBoost B2 (B without sender_account_age_min; comparison, D43), logistic regression
     (B features), and the rule baseline. XGBoost: tree_method=hist,
     scale_pos_weight = negatives/positives, early stopping on validation PR-AUC, small grid.
  4. Test metrics for all 4 on 9-10 Sep. Leakage guard: if any test PR-AUC > 0.9, STOP before
     storing anything (a score that good on this data would mean the future leaked in).
  5. Score every non-self transaction with variant B into tx_scores(tx_id, score, model_version).
  6. Global SHAP importance, 3 example explanations, TC6 check -> results/.
The API must not be running (this opens DuckDB for writing).
"""
import hashlib
import json
import sys
import time

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from fraudtrace import config
from fraudtrace.risk import explain as explain_mod
from fraudtrace.risk.features import (FEATURES_A, FEATURES_B, FEATURES_B2, build_tx_features,
                                      open_for_build)

MODEL_FILE = "risk_model_B.json"
# Heavy-tailed, non-negative inputs: logistic regression sees them on a log scale.
LOG_SCALE = ["amount_vs_sender_mean", "sender_out_count_24h", "sender_in_count_24h",
             "sender_distinct_receivers_24h", "receiver_distinct_senders_24h",
             "sender_passthrough_ratio_24h", "minutes_since_sender_last_inflow", "sender_account_age_min"]


class LeakageGuardTripped(RuntimeError):
    pass


# ------------------------------------------------------------------ data
def load_labelled(con) -> pd.DataFrame:
    """Features + label for 1-10 Sep (R5). Ground truth is read here, in training only."""
    cols = ", ".join(f"f.{c}" for c in FEATURES_A)
    df = con.execute(f"""
        SELECT f.tx_id, {cols}, f.sender_prior_tx_count, t.is_laundering AS y, t.ts_min // 1440 + 1 AS day
        FROM tx_features f JOIN transactions t USING (tx_id)
        WHERE t.ts_min < {config.RISK_TEST_DAYS[1]} * 1440 ORDER BY f.tx_id""").df()
    df[FEATURES_A] = df[FEATURES_A].astype("float32")
    return df


def split(df: pd.DataFrame) -> tuple:
    days = lambda rng: df[df.day.between(*rng)]
    return days(config.RISK_TRAIN_DAYS), days(config.RISK_VALID_DAYS), days(config.RISK_TEST_DAYS)


# ------------------------------------------------------------------ models
def fit_xgboost(train, valid, features: list) -> tuple:
    """Small grid; each candidate stops early on validation PR-AUC. Best = highest validation PR-AUC."""
    pos = float(train.y.sum())
    weight = (len(train) - pos) / pos
    grid = [dict(max_depth=d, learning_rate=lr, min_child_weight=mcw)
            for d in config.RISK_GRID["max_depth"] for lr in config.RISK_GRID["learning_rate"]
            for mcw in config.RISK_GRID["min_child_weight"]]
    tried, best = [], None
    for params in grid:
        model = xgb.XGBClassifier(tree_method="hist", n_estimators=config.RISK_MAX_TREES,
                                  early_stopping_rounds=config.RISK_EARLY_STOPPING, eval_metric="aucpr",
                                  scale_pos_weight=weight, n_jobs=config.RISK_THREADS,
                                  random_state=config.RISK_SEED, **params)
        model.fit(train[features], train.y, eval_set=[(valid[features], valid.y)], verbose=False)
        tried.append({**params, "trees": model.best_iteration + 1, "valid_pr_auc": round(model.best_score, 5)})
        if best is None or model.best_score > best.best_score:
            best = model
    return best, tried


def fit_logistic(train, features: list):
    """Missing values -> median + a 'was missing' flag; heavy-tailed counts on a log scale; balanced classes."""
    log_idx = [features.index(c) for c in LOG_SCALE if c in features]

    def log_some(X):
        X = np.array(X, dtype=np.float64, copy=True)
        X[:, log_idx] = np.log1p(np.clip(X[:, log_idx], 0, None))
        return X
    model = make_pipeline(FunctionTransformer(log_some), SimpleImputer(strategy="median", add_indicator=True),
                          StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000))
    return model.fit(train[features].to_numpy(), train.y)


def rule_score(df) -> np.ndarray:
    """Baseline rule: new payee AND amount > 3x the sender's average (missing average -> no)."""
    ratio = df["amount_vs_sender_mean"].fillna(0)
    return ((df["is_new_payee"] == 1) & (ratio > config.RISK_RULE_AMOUNT_RATIO)).astype(float).to_numpy()


# ------------------------------------------------------------------ metrics
def top_k(scores: np.ndarray, tx_ids: np.ndarray, k: int) -> np.ndarray:
    """Indices of the k highest scores; ties broken by tx_id (deterministic)."""
    return np.lexsort((tx_ids, -scores))[:k]


def metrics(df, scores: np.ndarray) -> dict:
    y, tx = df.y.to_numpy(), df.tx_id.to_numpy()
    n, pos = len(y), int(y.sum())
    out = {"n": n, "positives": pos, "pr_auc": average_precision_score(y, scores), "roc_auc": roc_auc_score(y, scores)}
    for share in (0.005, 0.01):
        k = int(np.ceil(share * n))
        hits = int(y[top_k(scores, tx, k)].sum())
        out[f"precision_top_{share:.1%}"] = hits / k
        out[f"recall_top_{share:.1%}"] = hits / pos
    for day in sorted(df.day.unique()):
        mask = (df.day == day).to_numpy()
        idx = top_k(scores[mask], tx[mask], 100)
        out[f"precision_at_100_day_{day}"] = float(y[mask][idx].mean())
    return {k: (round(v, 5) if isinstance(v, float) else v) for k, v in out.items()}


def tc6(test, scores: np.ndarray) -> dict:
    """TC6 (D32): ordinary large or new-payee payments from established senders should not be
    ranked high automatically. Pass if fewer than half of them are in the top 1% of test scores."""
    threshold = np.sort(scores)[::-1][int(np.ceil(0.01 * len(scores))) - 1]
    group = ((test.y == 0) & (test.sender_prior_tx_count >= config.RISK_TC6_MIN_PRIOR_TX)
             & ((test.amount_vs_sender_mean > 3) | (test.is_new_payee == 1))).to_numpy()
    in_top = int((scores[group] >= threshold).sum())
    share = in_top / max(int(group.sum()), 1)
    return {"group_size": int(group.sum()), "in_top_1pct": in_top, "share_in_top_1pct": round(share, 5),
            "top_1pct_threshold": float(threshold), "pass": share < 0.5}


# ------------------------------------------------------------------ store and explain
def save_model(model, features: list, data_version: str) -> str:
    """Save ONLY the trees up to the best iteration. Early stopping grows 50 extra trees; if they
    were saved, the margin would use them while SHAP and predict_proba stop at the best one, and
    base_value + sum(SHAP) would not equal the margin (TC14)."""
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    path = config.MODELS_DIR / MODEL_FILE
    best_trees = model.get_booster()[: model.best_iteration + 1]
    best_trees.feature_names = features
    best_trees.save_model(str(path))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    return f"risk-B-{digest}"        # the version names the exact model file


def store_scores(con, features: list, version: str, data_version: str, trained: dict) -> int:
    """Score EVERY non-self transaction (1-18 Sep) with the deployed model."""
    all_rows = con.execute(f"SELECT tx_id, {', '.join(features)} FROM tx_features ORDER BY tx_id").df()
    saved = explain_mod.RiskModel(config.MODELS_DIR / MODEL_FILE, features, version)   # score with the SAVED file
    scores = 1.0 / (1.0 + np.exp(-saved.margins(all_rows[features].to_numpy(dtype=np.float32)).astype(np.float64)))
    frame = pd.DataFrame({"tx_id": all_rows.tx_id, "score": scores.astype("float64"), "model_version": version})
    con.register("new_scores", frame)
    con.execute("DROP TABLE IF EXISTS tx_scores")
    con.execute("CREATE TABLE tx_scores AS SELECT tx_id, score, model_version FROM new_scores ORDER BY tx_id")
    con.execute("ALTER TABLE tx_scores ADD PRIMARY KEY (tx_id)")
    con.unregister("new_scores")
    con.execute("DROP TABLE IF EXISTS risk_model")
    con.execute("CREATE TABLE risk_model (key VARCHAR PRIMARY KEY, value VARCHAR NOT NULL)")
    info = {"model_version": version, "model_file": MODEL_FILE, "features": json.dumps(features),
            "variant": "B (no payment format)", "data_version": data_version, **trained}
    con.executemany("INSERT INTO risk_model VALUES (?, ?)", [(k, str(v)) for k, v in info.items()])
    return len(frame)


def global_shap(con, test, features: list) -> list:
    """Mean |SHAP| per feature on a fixed random sample of 20,000 test transactions."""
    model = explain_mod.RiskModel.load(con)
    sample = test.sample(n=min(20_000, len(test)), random_state=config.RISK_SEED)
    values, _ = model.shap_values(sample[features].to_numpy(dtype=np.float32))
    importance = np.abs(values).mean(axis=0)
    order = np.argsort(-importance)
    return [{"rank": r + 1, "feature": features[i], "mean_abs_shap": round(float(importance[i]), 5)}
            for r, i in enumerate(order)]


def example_explanations(con, test, scores_b: np.ndarray) -> list:
    """3 real laundering transactions from the test days: the highest-, a middle- and the lowest-
    scored one, so the examples are not cherry-picked."""
    laundering = test.assign(score=scores_b)[test.y == 1].sort_values(["score", "tx_id"], ascending=[False, True])
    picks = [laundering.iloc[0].tx_id, laundering.iloc[len(laundering) // 2].tx_id, laundering.iloc[-1].tx_id]
    model = explain_mod.RiskModel.load(con)
    return explain_mod.explain(con, model, [int(t) for t in picks])


# ------------------------------------------------------------------ main
def markdown_table(results: dict) -> str:
    cols = ["pr_auc", "roc_auc", "precision_top_0.5%", "recall_top_0.5%", "precision_top_1.0%",
            "recall_top_1.0%", "precision_at_100_day_9", "precision_at_100_day_10"]
    lines = ["| Model | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for name, m in results.items():
        lines.append(f"| {name} | " + " | ".join(f"{m[c]:.4f}" for c in cols) + " |")
    return "\n".join(lines)


def main() -> int:
    timings = {}
    t_all = time.perf_counter()
    con = open_for_build()
    data_version, = con.execute("SELECT value FROM build_manifest WHERE key = 'data_version'").fetchone()

    timings["features_s"] = round(build_tx_features(con), 1)
    df = load_labelled(con)
    train, valid, test = split(df)
    print(f"rows train {len(train):,} ({int(train.y.sum())} laundering), valid {len(valid):,} "
          f"({int(valid.y.sum())}), test {len(test):,} ({int(test.y.sum())})", flush=True)

    t = time.perf_counter()
    model_a, grid_a = fit_xgboost(train, valid, FEATURES_A)
    timings["xgboost_A_grid_s"] = round(time.perf_counter() - t, 1)
    t = time.perf_counter()
    model_b, grid_b = fit_xgboost(train, valid, FEATURES_B)
    timings["xgboost_B_grid_s"] = round(time.perf_counter() - t, 1)
    t = time.perf_counter()
    model_b2, grid_b2 = fit_xgboost(train, valid, FEATURES_B2)
    timings["xgboost_B2_grid_s"] = round(time.perf_counter() - t, 1)
    t = time.perf_counter()
    logreg = fit_logistic(train, FEATURES_B)
    timings["logistic_regression_s"] = round(time.perf_counter() - t, 1)

    scores = {
        "Rule baseline (new payee AND amount > 3x mean)": rule_score(test),
        "Logistic regression (B features)": logreg.predict_proba(test[FEATURES_B].to_numpy())[:, 1],
        "XGBoost A (with payment format)": model_a.predict_proba(test[FEATURES_A])[:, 1],
        "XGBoost B (no payment format, DEPLOYED)": model_b.predict_proba(test[FEATURES_B])[:, 1],
        "XGBoost B2 (B without sender_account_age_min)": model_b2.predict_proba(test[FEATURES_B2])[:, 1],
    }
    results = {name: metrics(test, s) for name, s in scores.items()}
    print(markdown_table(results), flush=True)

    config.RESULTS_DIR.mkdir(exist_ok=True)
    report = {"what": "Risk model test metrics, 9-10 Sep (synthetic IBM AML HI-Small data)",
              "data_version": data_version, "split": {"train": config.RISK_TRAIN_DAYS, "valid": config.RISK_VALID_DAYS,
                                                       "test": config.RISK_TEST_DAYS},
              "test_metrics": results, "grid_A": grid_a, "grid_B": grid_b, "grid_B2": grid_b2}
    too_good = {n: m["pr_auc"] for n, m in results.items() if m["pr_auc"] > config.RISK_LEAKAGE_GUARD_PR_AUC}
    if too_good:
        report["status"] = "STOPPED_LEAKAGE_GUARD"
        (config.RESULTS_DIR / "risk_metrics.json").write_text(json.dumps(report, indent=2) + "\n")
        raise LeakageGuardTripped(f"test PR-AUC above {config.RISK_LEAKAGE_GUARD_PR_AUC}: {too_good}. "
                                  "Investigate leakage before going on; nothing was stored.")

    t = time.perf_counter()
    version = save_model(model_b, FEATURES_B, data_version)
    trained = {"train_days": "1-6 Sep", "best_params": json.dumps({k: v for k, v in model_b.get_params().items()
                                                                   if k in config.RISK_GRID}),
               "trees": model_b.best_iteration + 1}
    n_scored = store_scores(con, FEATURES_B, version, data_version, trained)
    timings["scoring_s"] = round(time.perf_counter() - t, 1)

    report.update(status="OK", model_version=version, scored_transactions=n_scored,
                  tc6=tc6(test, scores["XGBoost B (no payment format, DEPLOYED)"]),
                  global_shap_B=global_shap(con, test, FEATURES_B),
                  examples=example_explanations(con, test, scores["XGBoost B (no payment format, DEPLOYED)"]))
    timings["total_s"] = round(time.perf_counter() - t_all, 1)
    report["timings"] = timings
    con.close()

    (config.RESULTS_DIR / "risk_metrics.json").write_text(json.dumps(report, indent=2) + "\n")
    (config.RESULTS_DIR / "risk_metrics.md").write_text(
        "# Risk model, test days 9-10 Sep\n\nSynthetic data (IBM AML HI-Small); supporting evidence only.\n\n"
        + markdown_table(results) + "\n\n## Global SHAP importance, variant B (mean |SHAP|, 20,000 test transactions)\n\n"
        + "| Rank | Feature | mean abs SHAP |\n|---|---|---|\n"
        + "\n".join(f"| {g['rank']} | {g['feature']} | {g['mean_abs_shap']:.4f} |" for g in report["global_shap_B"]) + "\n")
    print(json.dumps({k: report[k] for k in ("model_version", "scored_transactions", "tc6", "timings")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
