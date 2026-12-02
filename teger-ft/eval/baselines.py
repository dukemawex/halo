#!/usr/bin/env python3
"""Small classical baseline: TF-IDF + logistic regression on binary labels."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, f1_score, precision_recall_fscore_support
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[1]


def load_raw(path: Path) -> tuple[list[str], list[str]]:
    texts, labels = [], []
    with path.open() as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            texts.append(row["text"])
            labels.append(row["label"])
    return texts, labels


def main() -> None:
    train_path = ROOT / "data/processed/train.raw.jsonl"
    test_path = ROOT / "data/processed/test.raw.jsonl"
    if not train_path.exists():
        raise SystemExit("run build_dataset.py first")
    x_train, y_train = load_raw(train_path)
    x_test, y_test = load_raw(test_path)
    pipe = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=80_000)),
            ("clf", LogisticRegression(max_iter=200, class_weight="balanced")),
        ]
    )
    pipe.fit(x_train, y_train)
    pred = pipe.predict(x_test)
    report = classification_report(y_test, pred, digits=3)
    f1 = f1_score(y_test, pred, pos_label="phish")
    p, r, f, _ = precision_recall_fscore_support(y_test, pred, average="binary", pos_label="phish")
    out = {
        "model": "tfidf_logistic_regression",
        "n_train": len(x_train),
        "n_test": len(x_test),
        "phish_precision": p,
        "phish_recall": r,
        "phish_f1": f1,
        "confusion_matrix_labels": ["benign", "phish"],
        "confusion_matrix": confusion_matrix(y_test, pred, labels=["benign", "phish"]).tolist(),
        "report": report,
    }
    dest = ROOT / "reports/baseline_tfidf.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2))
    (ROOT / "reports/baseline_tfidf.txt").write_text(report)
    print(report)
    print(f"phish F1={f1:.3f}  wrote {dest}")


if __name__ == "__main__":
    main()
