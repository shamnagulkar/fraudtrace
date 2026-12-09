"""`make train-message`: download the UCI SMS Spam Collection if needed, fit the checker on the 80 %
training split and save it to data/models/message_checker.joblib. The test split is not looked at
here; E6 (`make eval E=e6`) measures it.
"""
import json
import sys

import joblib

from fraudtrace import config
from fraudtrace.message.checker import MessageChecker, build_pipeline
from fraudtrace.message.data import split


def main() -> int:
    s = split()
    model = build_pipeline().fit(s.train_texts, s.train_labels)
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    path = config.MODELS_DIR / config.MESSAGE_MODEL_FILE
    joblib.dump(model, path)
    checker = MessageChecker.load(path)
    print(json.dumps({"model": str(path), "checker_version": checker.version, "raw_rows": s.raw_rows,
                      "duplicates_removed": s.duplicates_removed, "train": len(s.train_texts),
                      "train_spam": sum(s.train_labels), "test": len(s.test_texts), "vocabulary": len(checker.vocab)},
                     indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
