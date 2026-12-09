"""The UCI SMS Spam Collection (optional O1): download, verify, load, split.

5,574 English SMS labelled spam or ham (Almeida & Gómez Hidalgo, 2011; free). It is SPAM vs HAM,
not scam-specific: most spam is marketing and premium-rate prize texts from the UK, and most ham is
personal chat. This is a stated limitation of the checker.

Exact duplicate texts are removed before the split (403 of them): otherwise the same message
would sit in both the training and the test set and the test metrics would be too optimistic.
A text that appears with both labels would be dropped too (there are none in this file).
"""
import hashlib
import io
import urllib.request
import zipfile
from pathlib import Path
from typing import NamedTuple

from sklearn.model_selection import train_test_split

from fraudtrace import config


class Split(NamedTuple):
    train_texts: list
    train_labels: list          # 1 = spam, 0 = ham
    test_texts: list
    test_labels: list
    raw_rows: int
    duplicates_removed: int


def data_file() -> Path:
    return config.MESSAGE_DATA_DIR / config.MESSAGE_DATA_FILE


def ensure_dataset() -> Path:
    """Download the zip from the UCI archive if the file is missing; always check its SHA-256."""
    path = data_file()
    if not path.exists():
        print(f"downloading {config.MESSAGE_DATA_URL}", flush=True)
        with urllib.request.urlopen(config.MESSAGE_DATA_URL, timeout=60) as resp:
            archive = zipfile.ZipFile(io.BytesIO(resp.read()))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(archive.read(config.MESSAGE_DATA_FILE))      # only this one member is extracted
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != config.MESSAGE_DATA_SHA256:
        raise RuntimeError(f"{path} has SHA-256 {digest}, expected {config.MESSAGE_DATA_SHA256}. "
                           "Download it again (or from Kaggle 'SMS Spam Collection Dataset') into data/raw/sms/.")
    return path


def load() -> tuple:
    """(texts, labels, raw_rows, duplicates_removed), first occurrence of each text kept."""
    labels_by_text, order, raw = {}, [], 0
    for line in ensure_dataset().read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        tag, text = line.split("\t", 1)
        raw += 1
        y = 1 if tag == "spam" else 0
        if text not in labels_by_text:
            labels_by_text[text] = {y}
            order.append(text)
        else:
            labels_by_text[text].add(y)
    texts = [t for t in order if len(labels_by_text[t]) == 1]           # drop texts with conflicting labels
    labels = [next(iter(labels_by_text[t])) for t in texts]
    return texts, labels, raw, raw - len(texts)


def split() -> Split:
    """Stratified 80/20 split with a fixed seed: the same split in training and in E6."""
    texts, labels, raw, dupes = load()
    tr_x, te_x, tr_y, te_y = train_test_split(texts, labels, test_size=config.MESSAGE_TEST_SHARE,
                                              stratify=labels, random_state=config.MESSAGE_SEED)
    return Split(tr_x, tr_y, te_x, te_y, raw, dupes)
