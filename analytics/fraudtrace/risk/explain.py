"""Risk explanations on demand (04_ALGORITHMS §4): score + SHAP values + top-3 reasons for up to
500 transactions. Used by POST /risk/explain and by `make train` for the example explanations.

SHAP: shap.TreeExplainer on the deployed XGBoost model (variant B). For each transaction,
    base_value + sum(SHAP values) = the model's margin (log-odds), and score = sigmoid(margin).
That additivity is checked by TC14.
"""
import json
import math
from functools import cached_property

import numpy as np
import shap
import xgboost as xgb

from fraudtrace import config
from fraudtrace.risk.reasons import top_reasons

NOTE = "Risk score from a model trained on synthetic data; supporting evidence only."

# Which part of the data the model saw (04 §4): days are 1-based September days.
PERIODS = [((1, 6), "TRAINING_PERIOD", "This day was used to train the model."),
           ((7, 8), "VALIDATION_PERIOD", "This day was used to tune the model."),
           ((9, 10), "TEST_PERIOD", "This day was held out to test the model."),
           ((11, 31), "OUTSIDE_VALIDATED_PERIOD", "After 10 Sep the model was never validated (almost no normal traffic).")]

SELF_TRANSFER_TEXT = "not scored: self-transfer"


class ModelNotTrained(RuntimeError):
    pass


def has_table(con, name: str) -> bool:
    return con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = ?", [name]).fetchone()[0] > 0


def deployed_model_info(con):
    """{key: value} of the risk_model table written by `make train`, or None before M5 training."""
    if not has_table(con, "risk_model"):
        return None
    return dict(con.execute("SELECT key, value FROM risk_model").fetchall())


def period_of(ts_min: int) -> tuple:
    day = ts_min // 1440 + 1
    for (first, last), code, text in PERIODS:
        if first <= day <= last:
            return code, text
    raise ValueError(f"day {day} outside the dataset")


class RiskModel:
    """The deployed model file plus its feature list (from the risk_model table)."""

    def __init__(self, model_file, features: list, version: str):
        self.booster = xgb.Booster()
        self.booster.load_model(str(model_file))
        self.features = features
        self.version = version

    @classmethod
    def load(cls, con) -> "RiskModel":
        info = deployed_model_info(con)
        if info is None:
            raise ModelNotTrained("risk model not trained: run `make train`")
        path = config.MODELS_DIR / info["model_file"]
        if not path.is_file():
            raise ModelNotTrained(f"{path} missing: run `make train`")
        return cls(path, json.loads(info["features"]), info["model_version"])

    @cached_property
    def explainer(self):
        return shap.TreeExplainer(self.booster)

    def margins(self, X: np.ndarray) -> np.ndarray:
        return self.booster.predict(xgb.DMatrix(X, feature_names=self.features), output_margin=True)

    def shap_values(self, X: np.ndarray) -> tuple:
        """(SHAP values per row and feature, base value)."""
        result = self.explainer(X)
        return result.values, float(np.ravel(result.base_values)[0])


def explain(con, model: RiskModel, tx_ids: list) -> list:
    """One entry per requested tx_id, in request order (duplicates are explained once each time)."""
    wanted = list(dict.fromkeys(tx_ids))
    cols = ", ".join(f"f.{c}" for c in model.features)
    placeholders = ", ".join("?" * len(wanted)) or "NULL"
    rows = con.execute(f"""
        SELECT t.tx_id, t.ts_min, t.is_self, t.amount_usd, t.payment_currency, t.receiving_currency,
               t.payment_format, s.score, {cols}
        FROM transactions t LEFT JOIN tx_features f USING (tx_id) LEFT JOIN tx_scores s USING (tx_id)
        WHERE t.tx_id IN ({placeholders})""", wanted).fetchall()
    found = {r[0]: r for r in rows}
    scored = [found[t] for t in wanted if t in found and not found[t][2] and found[t][7] is not None]

    by_id = {}
    if scored:
        X = np.array([[np.nan if v is None else v for v in r[8:]] for r in scored], dtype=np.float32)
        values, base = model.shap_values(X)
        margins = model.margins(X)
        for r, sv, margin, x in zip(scored, values, margins, X):
            tx = {"amount_usd": r[3], "payment_currency": r[4], "receiving_currency": r[5], "payment_format": r[6]}
            feats = [None if np.isnan(v) else float(v) for v in x]
            code, text = period_of(r[1])
            by_id[r[0]] = {
                "tx_id": r[0], "status": "SCORED", "score": r[7], "model_version": model.version,
                "base_value": base, "margin": float(margin),
                "top_reasons": top_reasons(r[0], model.features, feats, [float(v) for v in sv], tx,
                                           config.RISK_TOP_REASONS),
                "shap_values": {f: float(v) for f, v in zip(model.features, sv)},
                "feature_values": dict(zip(model.features, feats)),
                "period": code, "period_note": text, "note": NOTE}
    out = []
    for t in tx_ids:
        if t in by_id:
            out.append(by_id[t])
        elif t not in found:
            out.append({"tx_id": t, "status": "NOT_FOUND", "message": f"transaction {t} does not exist"})
        elif found[t][2]:
            out.append({"tx_id": t, "status": "NOT_SCORED_SELF_TRANSFER", "message": SELF_TRANSFER_TEXT})
        else:
            out.append({"tx_id": t, "status": "NOT_AVAILABLE", "message": "no score stored for this transaction"})
    return out


def sigmoid(margin: float) -> float:
    return 1.0 / (1.0 + math.exp(-margin))
