#!/usr/bin/env python3
"""TF-IDF baseline on the r3 mix, plus a cheap LoRA-or-zero-shot ensemble."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))
from eval.metrics import normalize_pred, score_predictions  # noqa: E402

SEED = 42


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def brief(scored: dict) -> dict:
    b, fmt, tac = scored["binary"], scored["format"], scored["tactics"]
    return {
        "accuracy": b["accuracy"],
        "phish_precision": b["phish_precision"],
        "phish_recall": b["phish_recall"],
        "phish_f1": b["phish_f1"],
        "false_positive_rate_benign": b["false_positive_rate_benign"],
        "format_valid_rate": fmt["format_valid_rate"],
        "tactic_set_micro_f1": tac["tactic_set_micro"]["f1"],
    }


def or_ensemble(a: list[dict], b: list[dict], tag: str) -> list[dict]:
    by_b = {r["id"]: r for r in b}
    out = []
    for ra in a:
        rb = by_b[ra["id"]]
        la = (ra.get("label") or "").lower()
        lb = (rb.get("label") or "").lower()
        # prefer the phish vote if either flags; copy tactics/explanation from the phish voter, else from a
        if la == "phish" or lb == "phish":
            src = ra if la == "phish" else rb
            pred = dict(src)
            pred["label"] = "phish"
        else:
            pred = dict(ra)
        pred["model"] = tag
        pred["format_valid"] = bool(ra.get("format_valid")) and bool(rb.get("format_valid", True))
        out.append(pred)
    return out


def run_tfidf() -> dict:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    train = [r for r in load_jsonl(ROOT / "data/processed_r3/train.raw.jsonl") if r.get("label") in {"phish", "benign"}]
    # unique ids only (drop upweight repeats if any slipped into raw — raw is unique)
    tests = {
        "original_test": load_jsonl(ROOT / "data/processed/test.raw.jsonl"),
        "gold_test_r2": load_jsonl(ROOT / "data/processed_r2/gold_test_r2.raw.jsonl"),
    }
    pipe = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=80_000)),
            ("clf", LogisticRegression(max_iter=400, class_weight="balanced", C=2.0, random_state=SEED)),
        ]
    )
    pipe.fit([r["text"] for r in train], [r["label"] for r in train])
    out = {}
    reports = ROOT / "reports"
    for name, golds in tests.items():
        preds = []
        yhat = pipe.predict([r["text"] for r in golds])
        for r, lab in zip(golds, yhat):
            preds.append(
                normalize_pred(
                    {"label": lab, "tactics": ["unknown"] if lab == "phish" else ["none"], "explanation": "tfidf-logistic"},
                    "ok",
                )
                | {"id": r["id"], "model": "tfidf_r3"}
            )
        dest = reports / f"metrics_tfidf_r3_{name}.json"
        scored = score_predictions(golds, preds)
        dest.write_text(json.dumps(scored, indent=2))
        with (reports / f"preds_tfidf_r3_{name}.jsonl").open("w") as f:
            for p in preds:
                f.write(json.dumps(p) + "\n")
        out[name] = brief(scored)
    return out


def main() -> int:
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    tfidf = run_tfidf()
    print("tfidf", json.dumps(tfidf, indent=2))

    ensembles = {}
    pairs = [
        (
            "r3_or_zero_shot_original",
            reports / "eval_r3_raw" / "metrics_r3_original_test.jsonl",
            reports / "eval_raw" / "preds_zero_shot.jsonl"
            if (reports / "eval_raw" / "preds_zero_shot.jsonl").exists()
            else reports / "eval_raw" / "preds_zero_shot.jsonl",
            ROOT / "data/processed/test.raw.jsonl",
        ),
    ]
    # discover pred files after eval download; this script is re-run then
    cand_r3_orig = list(reports.rglob("metrics_r3_original_test.jsonl")) + list(reports.rglob("preds_r3_original*.jsonl"))
    print("tfidf done; ensemble requires downloaded r3/zero-shot preds (run again after eval).")
    (reports / "baseline_tfidf_r3.json").write_text(json.dumps(tfidf, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
