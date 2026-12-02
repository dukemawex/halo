#!/usr/bin/env python3
"""Train the R3-train TF-IDF+LR baseline and score the packed ood_hard split."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))
from metrics import score_predictions  # noqa: E402

TRAIN = ROOT / "data/processed_r3/train.raw.jsonl"
GOLD = ROOT / "data/ood_hard/ood_hard.raw.jsonl"
PRED = ROOT / "reports/preds_tfidf_ood_hard.jsonl"
METRICS = ROOT / "reports/metrics_tfidf_ood_hard.json"


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def main() -> int:
    if not GOLD.exists():
        raise SystemExit(f"missing {GOLD}")
    train = [r for r in load_jsonl(TRAIN) if r.get("label") in {"phish", "benign"} and (r.get("text") or "").strip()]
    golds = load_jsonl(GOLD)
    pipe = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=80_000)),
            ("clf", LogisticRegression(max_iter=200, class_weight="balanced")),
        ]
    )
    pipe.fit([r["text"] for r in train], [r["label"] for r in train])
    pred_labels = pipe.predict([r["text"] for r in golds])
    preds = []
    for r, lab in zip(golds, pred_labels):
        preds.append(
            {
                "id": r["id"],
                "parse_status": "ok",
                "format_valid": True,
                "label": str(lab),
                "tactics": ["none"] if lab == "benign" else ["unknown"],
                "explanation": "tfidf_logistic_regression",
                "format_errors": [],
                "model": "tfidf_logistic_regression",
            }
        )
    PRED.parent.mkdir(parents=True, exist_ok=True)
    PRED.write_text("\n".join(json.dumps(p, ensure_ascii=False) for p in preds) + "\n")
    scored = score_predictions(golds, preds)
    scored["format"] = {
        "n": len(preds),
        "format_valid": None,
        "format_valid_rate": None,
        "note": "TF-IDF baseline emits a label only; JSON/format metrics do not apply.",
    }
    METRICS.write_text(json.dumps(scored, indent=2, ensure_ascii=False))
    b = scored["binary"]
    print(
        json.dumps(
            {
                "n": len(preds),
                "phish_f1": b["phish_f1"],
                "false_positive_rate_benign": b["false_positive_rate_benign"],
                "wrote": str(PRED),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
