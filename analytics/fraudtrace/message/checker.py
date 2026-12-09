"""Scam-message checker (04_ALGORITHMS §5, optional O1).

Model: TF-IDF of word 1-2 grams + logistic regression, trained on the UCI SMS Spam Collection
(stratified 80/20 split, `make train-message`). Output for one pasted message:
  score       = the model's spam probability (0-1)
  score_band  = LIKELY_SCAM (score >= 0.7), LIKELY_GENUINE (<= 0.3), otherwise UNCLEAR
  cues        = regex cues (cues.py), shown separately, they never change the score
  identifiers = URLs, phone numbers, UPI IDs, account-number-like strings in the text (identifiers.py),
                listed for the investigator, never matched against transactions (TC15)
  top_terms   = the 5 words/pairs with the largest contribution (coefficient x tf-idf);
                a positive weight pushes towards "scam", a negative one towards "genuine"
A message is VICTIM-SUPPLIED evidence that a person attaches to a case. The checker never sees
transactions and nothing links a message to a transaction (TC15).
"""
import hashlib

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from fraudtrace import config
from fraudtrace.message.cues import find_cues
from fraudtrace.message.identifiers import find_identifiers

SCORE_TITLE = ("Spam-likelihood (model trained on UCI SMS spam data; not calibrated for Indian bank messages)")
NOTE = ("Supporting evidence only. Read the scam cues and identifiers first; the score comes from a model trained "
        "on SMS spam (UCI), not on scam messages, and is not calibrated for Indian bank messages. The message is "
        "not linked to any transaction: matching an identifier to a trace is the investigator's decision.")


class CheckerNotTrained(RuntimeError):
    """No model file yet: run `make train-message` (API: 503)."""


def build_pipeline() -> Pipeline:
    """Fixed settings, chosen before looking at any result (no tuning on the test split)."""
    return Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=config.MESSAGE_NGRAMS, min_df=config.MESSAGE_MIN_DF,
                                  lowercase=True, sublinear_tf=True)),
        ("logreg", LogisticRegression(class_weight="balanced", max_iter=2000, random_state=config.MESSAGE_SEED)),
    ])


def band_for(score: float) -> str:
    if score >= config.MESSAGE_LIKELY_SCAM:
        return "LIKELY_SCAM"
    if score <= config.MESSAGE_LIKELY_GENUINE:
        return "LIKELY_GENUINE"
    return "UNCLEAR"


class MessageChecker:
    def __init__(self, pipeline: Pipeline, version: str):
        self.pipeline = pipeline
        self.version = version
        self.vocab = np.array(pipeline.named_steps["tfidf"].get_feature_names_out())
        self.coef = pipeline.named_steps["logreg"].coef_[0]

    @classmethod
    def load(cls, path=None) -> "MessageChecker":
        path = path or config.MODELS_DIR / config.MESSAGE_MODEL_FILE
        if not path.exists():
            raise CheckerNotTrained("The message checker is not trained yet: run `make train-message`.")
        version = "msg-" + hashlib.sha256(path.read_bytes()).hexdigest()[:12]   # names the exact model file
        return cls(joblib.load(path), version)

    def scores(self, texts: list) -> np.ndarray:
        return self.pipeline.predict_proba(texts)[:, 1]

    def top_terms(self, text: str) -> list:
        """The words/pairs of THIS message with the largest |coefficient x tf-idf|."""
        x = self.pipeline.named_steps["tfidf"].transform([text])
        contrib = x.data * self.coef[x.indices]
        order = np.argsort(-np.abs(contrib))[:config.MESSAGE_TOP_TERMS]
        return [{"term": str(self.vocab[x.indices[i]]), "weight": round(float(contrib[i]), 4)} for i in order]

    def analyze(self, text: str) -> dict:
        score = float(self.scores([text])[0])
        # Order of the fields = the order the UI and report show them: cues, identifiers, then the score.
        return {"cues": find_cues(text), "identifiers": find_identifiers(text),
                "score": round(score, 4), "score_title": SCORE_TITLE, "score_band": band_for(score),
                "top_terms": self.top_terms(text), "checker_version": self.version, "note": NOTE}
