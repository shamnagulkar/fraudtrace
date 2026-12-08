"""Plain-language reasons (04_ALGORITHMS §4): the top 3 features that RAISED a transaction's
score (largest positive SHAP values), each written as a sentence with the real value.

The sentences state facts about the transaction. They do not say the transaction is criminal:
the score is supporting evidence from a model trained on synthetic data.
"""
import math


def duration(minutes: float) -> str:
    if minutes < 60:
        return f"{minutes:.0f} minute{'s' if round(minutes) != 1 else ''}"
    if minutes < 48 * 60:
        return f"{minutes / 60:.1f} hours"
    return f"{minutes / 1440:.1f} days"


def missing(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def reason_text(feature: str, value, tx: dict) -> str:
    """One sentence for one feature value. `tx` gives context: amount_usd and the currencies."""
    v = value
    if feature == "log_amount_usd":
        return f"Amount of {tx['amount_usd']:,.2f} USD."
    if feature == "amount_vs_sender_mean":
        return ("The sender has fewer than 3 earlier payments, so its usual amount is unknown." if missing(v)
                else f"Amount is {v:.1f}× this account's average outgoing payment.")
    if feature == "is_new_payee":
        return "First ever payment from this account to this payee." if v == 1 else "This account has paid this payee before."
    if feature == "sender_out_count_24h":
        return f"The sender made {int(v)} payment(s) in the previous 24 h."
    if feature == "sender_in_count_24h":
        return f"The sender received {int(v)} payment(s) in the previous 24 h."
    if feature == "sender_distinct_receivers_24h":
        return f"The sender paid {int(v)} different account(s) in the previous 24 h."
    if feature == "receiver_distinct_senders_24h":
        return f"Receiver got money from {int(v)} different account(s) in the previous 24 h."
    if feature == "sender_passthrough_ratio_24h":
        return ("The sender received no money in the previous 24 h." if missing(v)
                else f"In the previous 24 h the sender paid out {v:.0%} of what it received.")
    if feature == "minutes_since_sender_last_inflow":
        return ("The sender has not received any money earlier in the data." if missing(v)
                else f"Sent {duration(v)} after the account received funds.")
    if feature == "sender_account_age_min":
        # Time since the sender's first transaction IN THIS DATASET (it starts on 1 Sep 2022),
        # not the real age of the account (D43).
        return ("This is the sender's first transaction in this dataset." if v == 0
                else f"The sender's first transaction in this dataset was {duration(v)} earlier.")
    if feature == "hour_of_day":
        return f"Sent between {int(v):02d}:00 and {int(v):02d}:59."
    if feature == "cross_bank":
        return "Payment to an account at another bank." if v == 1 else "Payment within the same bank."
    if feature == "cross_currency":
        return (f"Paid in {tx['payment_currency']}, received in {tx['receiving_currency']}." if v == 1
                else "Same currency on both sides.")
    if feature.startswith("format_"):
        return f"Payment format: {tx['payment_format']}."
    raise ValueError(f"no reason template for feature {feature}")


def top_reasons(tx_id: int, features: list, values: list, shap_values: list, tx: dict, n: int) -> list:
    """The n largest POSITIVE contributions, biggest first (ties: feature order)."""
    order = sorted(range(len(features)), key=lambda i: (-shap_values[i], i))
    reasons = []
    for i in order[:n]:
        if shap_values[i] <= 0:
            break                                   # only features that raised the score
        value = None if missing(values[i]) else values[i]
        reasons.append({"feature": features[i], "value": value, "shap": shap_values[i], "tx_id": tx_id,
                        "text": reason_text(features[i], value, tx)})
    return reasons
