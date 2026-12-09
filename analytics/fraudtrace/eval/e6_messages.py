"""E6 Scam-message checker (optional O1, 06 §2).

1. Test-split metrics of the trained checker on the UCI SMS Spam Collection (stratified 20 %, never
   used for training or for any choice): precision, recall, F1 at 0.5 (the model's own decision) and
   at the LIKELY_SCAM band (0.7), PR-AUC, ROC-AUC, confusion counts; the highest-scored genuine
   messages (false positives) and the lowest-scored spam (false negatives). Cue rates on both classes.
2. A reproduction check: refitting the fixed pipeline on the training split gives the same scores.
3. Ten hand-written Indian-context messages (5 scam, 5 genuine bank alerts), written before E6 was
   run: a QUALITATIVE check only, not counted in any metric, and nothing was tuned on them.

The data is SPAM vs HAM (mostly UK marketing / premium-rate texts vs personal chat), not scam vs
genuine bank messages; every table says so.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score, precision_recall_curve,  # noqa: E402
                             precision_score, recall_score, roc_auc_score)

from fraudtrace import config  # noqa: E402
from fraudtrace.eval.common import save_chart, write_json, write_table  # noqa: E402
from fraudtrace.message.checker import MessageChecker, build_pipeline  # noqa: E402
from fraudtrace.message.cues import find_cues  # noqa: E402
from fraudtrace.message.data import split  # noqa: E402
from fraudtrace.message.identifiers import find_identifiers  # noqa: E402

DATA_NOTE = ("UCI SMS Spam Collection (Almeida & Gómez Hidalgo 2011): SPAM vs HAM, mostly UK marketing and "
             "premium-rate texts vs personal chat. NOT scam-specific and NOT Indian bank messages.")
EXAMPLES = 10

# Written before E6 was run; qualitative only (not in any metric, nothing tuned on them).
HAND_WRITTEN = [
    ("H1", "KYC", "scam", "Dear Customer, your SBI account will be blocked today due to pending KYC. Update your PAN "
                          "immediately at http://sbi-kyc-update.in/verify to avoid suspension."),
    ("H2", "UPI collect", "scam", "Congratulations! You have received a cashback of Rs 2,000 from PhonePe. Approve the "
                                  "collect request on your UPI app and enter your UPI PIN to receive it in your account."),
    ("H3", "OTP", "scam", "This is HDFC Bank customer care. A suspicious transaction was found on your card. Please share "
                          "the OTP you just received to cancel it, otherwise Rs 49,999 will be debited. Call 9123456789."),
    ("H4", "Courier", "scam", "India Post: your parcel is held at our warehouse due to an incomplete address. Pay Rs 25 "
                              "redelivery fee within 24 hours at https://indiapost-redeliver.top/pay or it will be returned."),
    ("H5", "Lottery", "scam", "KBC Lucky Draw: your mobile number has won Rs 25,00,000! To claim your prize send Rs 8,500 "
                              "processing fee to kbc.prize2026@ybl and WhatsApp +91 98765 43210."),
    ("G1", "OTP alert", "genuine", "123456 is your OTP for a transaction of Rs 2,500.00 at AMAZON on HDFC Bank card XX1234. "
                                   "Valid for 10 mins. Do not share this OTP with anyone. -HDFC Bank"),
    ("G2", "Credit alert", "genuine", "Rs 5,000.00 credited to your a/c XX4321 on 08-12-26 by UPI ref 634512345678. "
                                      "Avl bal Rs 12,340.50. -SBI"),
    ("G3", "Debit alert", "genuine", "Your A/c XX7788 is debited for Rs 1,250.00 on 07-12-26 towards NEFT to RAMESH K. "
                                     "If not done by you, call 1800 1234 (toll free). -ICICI Bank"),
    ("G4", "Bill reminder", "genuine", "Dear Customer, your credit card statement for Nov is generated. Total due Rs 8,420.00, "
                                       "minimum due Rs 421.00, due date 22-12-26. Ignore if already paid. -Axis Bank"),
    ("G5", "Fraud warning", "genuine", "Bank never asks for your PIN, OTP or password. Never share them with anyone, "
                                       "even if the caller says they are from the bank. -SBI"),
]


def metrics_at(y, scores, threshold) -> dict:
    pred = (scores >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {"threshold": threshold, "precision": precision_score(y, pred, zero_division=0),
            "recall": recall_score(y, pred), "f1": f1_score(y, pred), "tp": int(tp), "fp": int(fp),
            "fn": int(fn), "tn": int(tn)}


def short(text: str, n: int = 140) -> str:
    text = " ".join(text.split()).replace("|", "/")
    return text if len(text) <= n else text[:n - 1] + "…"


def run() -> dict:
    s = split()
    checker = MessageChecker.load()
    y = np.array(s.test_labels)
    scores = checker.scores(s.test_texts)

    # reproduction: the saved model == the fixed pipeline refitted on the same training split
    refit = build_pipeline().fit(s.train_texts, s.train_labels)
    reproduces = bool(np.allclose(refit.predict_proba(s.test_texts)[:, 1], scores, atol=1e-9))
    if not reproduces:
        raise RuntimeError("the saved message checker does not match a refit on the training split: "
                           "run `make train-message` again")

    counts = (f"{len(s.test_texts):,} test messages ({int(y.sum())} spam, {int(len(y) - y.sum())} ham) from "
              f"{s.raw_rows:,} rows after removing {s.duplicates_removed} exact duplicates; stratified 80/20 split, "
              f"seed {config.MESSAGE_SEED}; training {len(s.train_texts):,} messages")
    model_note = (f"Checker {checker.version}: TF-IDF word 1–2 grams (min_df {config.MESSAGE_MIN_DF}) + logistic "
                  f"regression (balanced class weights); settings fixed before evaluation, no tuning")
    pr_auc = float(average_precision_score(y, scores))
    roc = float(roc_auc_score(y, scores))
    rows = []
    for thr, name in [(0.5, "0.5 (model decision)"), (config.MESSAGE_LIKELY_SCAM, "0.7 (LIKELY_SCAM band)")]:
        m = metrics_at(y, scores, thr)
        rows.append({"threshold": name, **{k: m[k] for k in ("precision", "recall", "f1", "tp", "fp", "fn", "tn")},
                     "pr_auc": pr_auc, "roc_auc": roc})
    unclear = int(((scores > config.MESSAGE_LIKELY_GENUINE) & (scores < config.MESSAGE_LIKELY_SCAM)).sum())
    write_table("e6_message_metrics", rows,
                ["threshold", "precision", "recall", "f1", "pr_auc", "roc_auc", "tp", "fp", "fn", "tn"],
                ["E6 Message checker on the UCI test split (spam = positive)", DATA_NOTE, counts, model_note,
                 f"{unclear} test messages ({unclear / len(y):.1%}) fall in the UNCLEAR band (0.3–0.7)",
                 f"Reproduces `make train-message`: {reproduces}"],
                headers={"threshold": "Threshold", "precision": "Precision", "recall": "Recall", "f1": "F1",
                         "pr_auc": "PR-AUC", "roc_auc": "ROC-AUC", "tp": "TP", "fp": "FP", "fn": "FN", "tn": "TN"},
                col_digits={"tp": 0, "fp": 0, "fn": 0, "tn": 0})

    # error examples, chosen by rank (not by hand)
    order = np.argsort(-scores)
    fps = [i for i in order if y[i] == 0][:EXAMPLES]
    fns = [i for i in order[::-1] if y[i] == 1][:EXAMPLES]
    ex_rows = ([{"kind": "false positive (ham, highest scores)", "score": float(scores[i]), "text": short(s.test_texts[i])}
                for i in fps] +
               [{"kind": "false negative (spam, lowest scores)", "score": float(scores[i]), "text": short(s.test_texts[i])}
                for i in fns])
    fp_at_05 = int(((scores >= 0.5) & (y == 0)).sum())
    write_table("e6_error_examples", ex_rows, ["kind", "score", "text"],
                [f"E6 The {EXAMPLES} highest-scored ham and {EXAMPLES} lowest-scored spam messages of the test split",
                 DATA_NOTE, counts, f"Chosen by rank, not by hand; {fp_at_05} ham messages score ≥ 0.5 in total"],
                headers={"kind": "Kind", "score": "Score", "text": "Message (shortened)"})

    # cues on the UCI test split: how often each cue fires on spam and on ham
    cue_codes = ["LINK", "URGENCY", "ACCOUNT_THREAT", "CREDENTIAL_REQUEST", "PRIZE_OR_REFUND", "PAYMENT_REQUEST"]
    fired = [{c["code"] for c in find_cues(t)} for t in s.test_texts]
    cue_rows = []
    for code in cue_codes + ["ANY"]:
        hit = np.array([bool(f) if code == "ANY" else code in f for f in fired])
        cue_rows.append({"cue": code, "spam_share": float(hit[y == 1].mean()), "ham_share": float(hit[y == 0].mean())})
    write_table("e6_cue_rates", cue_rows, ["cue", "spam_share", "ham_share"],
                ["E6 Share of UCI test messages on which each regex cue fires", DATA_NOTE, counts,
                 "Cues were written for Indian bank scams before E6 and are shown separately from the score; "
                 "on UK spam they mainly see links and prizes"],
                headers={"cue": "Cue", "spam_share": "Spam", "ham_share": "Ham"})

    # hand-written Indian-context messages: qualitative only
    hand_rows = []
    for hid, kind, truth, text in HAND_WRITTEN:
        a = checker.analyze(text)
        hand_rows.append({"id": hid, "kind": kind, "written_as": truth, "cues": ", ".join(c["code"] for c in a["cues"]) or "none",
                          "identifiers": ", ".join(f"{i['type']} {i['value']}" for i in a["identifiers"]) or "none",
                          "score": a["score"], "score_band": a["score_band"], "text": short(text, 200)})
    scam = [r for r in hand_rows if r["written_as"] == "scam"]
    genuine = [r for r in hand_rows if r["written_as"] == "genuine"]
    write_table("e6_indian_messages", hand_rows,
                ["id", "kind", "written_as", "cues", "identifiers", "score", "score_band", "text"],
                ["E6 Ten hand-written Indian-context messages: QUALITATIVE check only, not counted in any metric",
                 "Written by the team before E6 was run; nothing was tuned on them. 'Written as' is the author's intent, not data",
                 f"{model_note}. Score = spam-likelihood, not calibrated for Indian bank messages"],
                headers={"id": "ID", "kind": "Kind", "written_as": "Written as", "cues": "Cues (1)",
                         "identifiers": "Identifiers (2)", "score": "Score (3)", "score_band": "Band", "text": "Message"})

    # chart: precision-recall curve on the UCI test split
    p, r, _ = precision_recall_curve(y, scores)
    fig, ax = plt.subplots(figsize=(6, 4.5))
    ax.plot(r, p, color="#2557c7", lw=2, label=f"checker (PR-AUC {pr_auc:.3f})")
    ax.axhline(y.mean(), color="#cbd5e1", ls="--", lw=1, label=f"base rate {y.mean():.3f}")
    for row, marker in zip(rows, ["o", "s"]):
        ax.plot(row["recall"], row["precision"], marker, color="#e8710a", label=f"threshold {row['threshold']}")
    ax.set_xlabel("recall")
    ax.set_ylabel("precision")
    ax.set_ylim(0, 1.02)
    ax.set_title("E6 Message checker, UCI SMS test split")
    ax.legend(fontsize=7, loc="lower left")
    save_chart(fig, "e6_pr_curve", f"{DATA_NOTE} {counts}.")

    summary = {"checker_version": checker.version, "data": DATA_NOTE, "test_messages": len(y), "test_spam": int(y.sum()),
               "duplicates_removed": s.duplicates_removed, "pr_auc": pr_auc, "roc_auc": roc,
               "at_0_5": metrics_at(y, scores, 0.5), "at_0_7": metrics_at(y, scores, config.MESSAGE_LIKELY_SCAM),
               "unclear_share": unclear / len(y), "reproduces_make_train_message": reproduces,
               "cue_any_spam": cue_rows[-1]["spam_share"], "cue_any_ham": cue_rows[-1]["ham_share"],
               "indian": {"scam_scores": [r["score"] for r in scam], "genuine_scores": [r["score"] for r in genuine],
                          "scam_with_cue": sum(r["cues"] != "none" for r in scam),
                          "genuine_with_cue": sum(r["cues"] != "none" for r in genuine),
                          "scam_likely_scam": sum(r["score_band"] == "LIKELY_SCAM" for r in scam),
                          "genuine_likely_genuine": sum(r["score_band"] == "LIKELY_GENUINE" for r in genuine)}}
    write_json("e6_summary", summary)
    return summary
