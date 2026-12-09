"""Scam cues (04 §5): simple regular expressions, shown SEPARATELY from the model score.

The model learns from UK spam texts; the cues add what an Indian bank investigator looks for in a
scam message, and each one quotes the words that triggered it, so a person can check it at a glance.
They never change the score.

  LINK                 a web link or short URL
  URGENCY              "immediately", "within 24 hours", "expires today", ...
  ACCOUNT_THREAT       KYC / PAN / Aadhaar update, account or card "blocked", "suspended", ...
  CREDENTIAL_REQUEST   asks the reader to share or enter an OTP, PIN, CVV or password
                       (not when it says "do not share" / "never share", as genuine bank alerts do)
  PRIZE_OR_REFUND      prize, lottery, lucky draw, reward, cashback, refund, claim
  PAYMENT_REQUEST      asks the reader to pay a fee, send money or approve a UPI collect request
"""
import re

FLAGS = re.IGNORECASE

CUES = [
    ("LINK", "Contains a link", [
        r"https?://\S+", r"\bwww\.\S+",
        r"\b(?:bit\.ly|tinyurl\.com|goo\.gl|t\.co|cutt\.ly|rb\.gy|is\.gd|shorturl\.at)/\S*",
        r"\b[a-z0-9-]+\.(?:com|in|net|org|info|xyz|top|link|site|online|live|club)/\S*"]),
    ("URGENCY", "Urgency or a deadline", [
        r"\b(?:immediately|urgent(?:ly)?|asap|act now|last chance|final (?:notice|warning|reminder))\b",
        r"\bwithin \d+\s*(?:hours?|hrs?|minutes?|mins?|days?)\b", r"\b24\s*(?:hours?|hrs?)\b",
        r"\b(?:today itself|before midnight|expires? (?:today|tonight|soon)|will expire)\b"]),
    ("ACCOUNT_THREAT", "Threat to block an account, or a KYC/PAN/Aadhaar update", [
        r"\bkyc\b",
        r"\b(?:pan|aadhaa?r)\b.{0,30}\b(?:update|link|verify|expired?)\b",
        r"\b(?:update|link|verify)\b.{0,30}\b(?:pan|aadhaa?r)\b",
        r"\b(?:account|a/c|card|sim|wallet|netbanking)\b.{0,40}\b(?:block(?:ed)?|suspend(?:ed)?|deactivat(?:e|ed)|frozen|freeze|on hold)\b",
        r"\b(?:block(?:ed)?|suspend(?:ed)?|deactivat(?:e|ed)|frozen)\b.{0,40}\b(?:account|a/c|card|sim|wallet)\b"]),
    ("CREDENTIAL_REQUEST", "Asks for an OTP, PIN, CVV or password", [
        r"\b(?:share|send|tell|provide|give|reply with|enter|confirm|forward)\b.{0,30}\b(?:otp|m?pin|cvv|password|passcode|card number)\b",
        r"\b(?:otp|m?pin|cvv|password)\b.{0,30}\b(?:share|send it|tell|provide|give|reply)\b"]),
    ("PRIZE_OR_REFUND", "Prize, lottery, reward or refund", [
        r"\b(?:won|winner|lottery|lucky draw|prize|reward|jackpot|cash ?back|refund|bonus|kbc)\b",
        r"\bclaim\b"]),
    ("PAYMENT_REQUEST", "Asks for a payment or a UPI approval", [
        r"\b(?:pay|send|transfer|deposit)\s+(?:rs\.?|inr|₹|\d)",
        r"\b(?:processing|registration|delivery|customs|clearance|activation|release)\s+(?:fee|charges?)\b",
        r"\bcollect request\b", r"\b(?:approve|accept)\b.{0,30}\b(?:request|upi|payment)\b",
        r"\bupi\b.{0,30}\b(?:pay|send|approve|accept|pin)\b"]),
]

# Genuine alerts warn "do not share your OTP": a credential cue preceded by a negation is not a cue.
NEGATION = re.compile(r"\b(?:not|never|don'?t|do not|no one|nobody)\b[^.!?]{0,15}$", FLAGS)
COMPILED = [(code, label, [re.compile(p, FLAGS) for p in patterns]) for code, label, patterns in CUES]


def find_cues(text: str) -> list:
    """Every cue present, with the first piece of text that triggered it."""
    out = []
    for code, label, patterns in COMPILED:
        hit = None
        for pattern in patterns:
            for m in pattern.finditer(text):
                if code == "CREDENTIAL_REQUEST" and NEGATION.search(text[max(0, m.start() - 25):m.start()]):
                    continue
                if code == "CREDENTIAL_REQUEST" and NEGATION.search(m.group(0)):
                    continue                                   # "OTP ... do not share"
                hit = m.group(0)
                break
            if hit:
                break
        if hit:
            out.append({"code": code, "description": label, "evidence": hit[:60]})
    return out
