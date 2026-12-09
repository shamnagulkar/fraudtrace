"""Identifiers mentioned in a victim-supplied message: URLs, phone numbers, UPI IDs and
account-number-like strings (user decision after the O1 check, D52).

They are LISTED for the investigator, never matched against traces or transactions by the system:
whether "XX4321" in a message is an account in the trace is a human judgement (TC15).

  URL             http(s)://…, www.…, short links, bare domains with a path
  PHONE           Indian mobile numbers (+91 / 0 / 10 digits starting 6-9) and other 10-13 digit
                  numbers written with + or 0 in front (e.g. UK premium-rate 09061701461)
  UPI_ID          name@handle with no domain after the handle (an e-mail address has one: name@gmail.com);
                  a full stop ending the sentence is fine
  ACCOUNT_NUMBER  9-18 digit numbers that are not phone numbers, and masked numbers such as
                  XX1234, ****1234 or a/c ...1234 (references and card numbers also look like this)
"""
import re

FLAGS = re.IGNORECASE
URL = re.compile(r"https?://[^\s<>\"']+|\bwww\.[^\s<>\"']+"
                 r"|\b(?:bit\.ly|tinyurl\.com|goo\.gl|t\.co|cutt\.ly|rb\.gy|is\.gd|shorturl\.at)/[^\s<>\"']*"
                 r"|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|in|net|org|info|xyz|top|link|site|online|live|club)/[^\s<>\"']*",
                 FLAGS)
UPI = re.compile(r"(?<![\w.@-])[a-z0-9][a-z0-9._-]{1,255}@[a-z][a-z0-9]{1,63}\b(?![@\w]|\.\w)", FLAGS)
# A run of digits with optional spaces/dashes inside, optionally starting with + : candidates for
# phone and account numbers; classified by digit count and prefix below.
NUMBER = re.compile(r"(?<![\w.,])\+?\d[\d \-]{7,22}\d(?![\w.,]\d)")
MASKED = re.compile(r"(?<![\w*.])(?:x{2,}|\*{2,}|\.{3})\d{3,6}\b|\b(?:a/c|acc?t?|account)\s*(?:no\.?|number)?\s*[:#]?\s*(?:x+|\*+)?\d{3,6}\b",
                     FLAGS)


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def classify_number(raw: str):
    """PHONE, ACCOUNT_NUMBER or None (too short / an amount / an OTP)."""
    d = _digits(raw)
    if raw.startswith("+"):
        return "PHONE" if 10 <= len(d) <= 13 else None
    if len(d) == 10 and d[0] in "6789":
        return "PHONE"                                           # Indian mobile
    if len(d) == 12 and d.startswith("91") and d[2] in "6789":
        return "PHONE"                                           # 91 + mobile
    if d.startswith("0") and 10 <= len(d) <= 12:
        return "PHONE"                                           # 0 + mobile / landline / UK 09…
    if 9 <= len(d) <= 18:
        return "ACCOUNT_NUMBER"
    return None


def find_identifiers(text: str) -> list:
    """[{type, value}] in order of appearance, without duplicates."""
    found = []                                                   # (start, type, value)
    taken = []                                                   # character spans already used

    def free(m):
        return all(m.end() <= a or m.start() >= b for a, b in taken)

    for m in URL.finditer(text):
        value = m.group(0).rstrip(".,;:!?)")
        found.append((m.start(), "URL", value))
        taken.append((m.start(), m.start() + len(value)))
    for m in UPI.finditer(text):
        if free(m):
            found.append((m.start(), "UPI_ID", m.group(0)))
            taken.append(m.span())
    for m in MASKED.finditer(text):
        if free(m):
            found.append((m.start(), "ACCOUNT_NUMBER", m.group(0).strip()))
            taken.append(m.span())
    for m in NUMBER.finditer(text):
        if not free(m):
            continue
        kind = classify_number(m.group(0).strip())
        if kind:
            found.append((m.start(), kind, m.group(0).strip()))
            taken.append(m.span())
    out, seen = [], set()
    for _, kind, value in sorted(found):
        if (kind, value.lower()) not in seen:
            seen.add((kind, value.lower()))
            out.append({"type": kind, "value": value})
    return out
