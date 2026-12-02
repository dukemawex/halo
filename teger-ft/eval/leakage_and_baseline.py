#!/usr/bin/env python3
"""Train/test near-duplicate check + TF-IDF baseline on the current splits."""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
sys.path.insert(0, str(ROOT))
from metrics import load_raw, score_predictions  # noqa: E402

WS = re.compile(r"\s+")


def norm_text(s: str) -> str:
    return WS.sub(" ", (s or "").strip().lower())


def main() -> int:
    train = load_raw(ROOT / "data/processed/train.raw.jsonl")
    test = load_raw(ROOT / "data/processed/test.raw.jsonl")
    val = load_raw(ROOT / "data/processed/val.raw.jsonl")

    def index_by_norm(rows):
        m = defaultdict(list)
        for r in rows:
            m[norm_text(r["text"])].append(r["id"])
        return m

    tr_n = index_by_norm(train)
    te_n = index_by_norm(test)
    exact = []
    for t, ids in te_n.items():
        if t and t in tr_n:
            exact.append({"text_norm_chars": len(t), "test_ids": ids, "train_ids": tr_n[t], "preview": t[:180]})

    # Internal test dups (same split) are not leakage but noted
    test_internal = sum(1 for t, ids in te_n.items() if len(ids) > 1)

    train_texts = [norm_text(r["text"]) for r in train]
    test_texts = [norm_text(r["text"]) for r in test]
    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=80_000)
    x_tr = vec.fit_transform(train_texts)
    x_te = vec.transform(test_texts)

    # Chunked max cosine to keep memory bounded
    chunk = 400
    max_sim = np.zeros(len(test), dtype=np.float32)
    arg_sim = np.zeros(len(test), dtype=np.int32)
    for i in range(0, len(test), chunk):
        sims = cosine_similarity(x_te[i : i + chunk], x_tr)
        arg_sim[i : i + chunk] = sims.argmax(axis=1)
        max_sim[i : i + chunk] = sims.max(axis=1)

    thresholds = (0.99, 0.95, 0.90, 0.85)
    counts = {f"cosine_ge_{t}": int((max_sim >= t).sum()) for t in thresholds}

    def examples(thresh: float, k: int = 8):
        out = []
        order = np.argsort(-max_sim)
        for j in order:
            if max_sim[j] < thresh:
                break
            if norm_text(test[j]["text"]) in tr_n:
                continue  # already counted as exact
            tr = train[int(arg_sim[j])]
            out.append(
                {
                    "cosine": float(max_sim[j]),
                    "test_id": test[j]["id"],
                    "train_id": tr["id"],
                    "test_label": test[j]["label"],
                    "train_label": tr["label"],
                    "test_source": test[j].get("source"),
                    "train_source": tr.get("source"),
                    "same_label": test[j]["label"] == tr["label"],
                    "test_preview": test[j]["text"][:160].replace("\n", " "),
                    "train_preview": tr["text"][:160].replace("\n", " "),
                }
            )
            if len(out) >= k:
                break
        return out

    # TF-IDF baseline predictions + full metric suite
    pipe = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=80_000)),
            ("clf", LogisticRegression(max_iter=200, class_weight="balanced")),
        ]
    )
    pipe.fit([r["text"] for r in train], [r["label"] for r in train])
    pred_labels = pipe.predict([r["text"] for r in test])
    tfidf_preds = []
    for r, lab in zip(test, pred_labels):
        tactics = ["none"] if lab == "benign" else ["unknown"]
        tfidf_preds.append(
            {
                "id": r["id"],
                "parse_status": "ok",
                "format_valid": True,
                "label": str(lab),
                "tactics": tactics,
                "explanation": "tfidf_logistic_regression",
                "format_errors": [],
                "model": "tfidf_logistic_regression",
            }
        )
    # Format validity is not meaningful for the classical baseline (it does not emit JSON).
    scored = score_predictions(test, tfidf_preds)
    scored["format"] = {
        "n": len(tfidf_preds),
        "format_valid": None,
        "format_valid_rate": None,
        "note": "TF-IDF baseline emits a label only; JSON/format metrics do not apply.",
    }
    for sl in scored.get("slices", {}).values():
        if isinstance(sl, dict) and "format" in sl:
            sl["format"] = {"note": "n/a for TF-IDF"}

    leakage = {
        "n_train": len(train),
        "n_val": len(val),
        "n_test": len(test),
        "exact_normalized_duplicates_test_in_train": len(exact),
        "exact_duplicate_test_rows": sum(len(x["test_ids"]) for x in exact),
        "test_internal_normalized_dup_groups": test_internal,
        "near_duplicate_counts": counts,
        "max_cosine_stats": {
            "mean": float(max_sim.mean()),
            "median": float(np.median(max_sim)),
            "p90": float(np.percentile(max_sim, 90)),
            "p95": float(np.percentile(max_sim, 95)),
            "p99": float(np.percentile(max_sim, 99)),
            "max": float(max_sim.max()),
        },
        "exact_examples": exact[:12],
        "near_dup_examples_ge_0.95": examples(0.95, 10),
        "near_dup_examples_ge_0.90": examples(0.90, 8),
        "note": "Exact dups use whitespace/case-normalized full text. Near-dups are TF-IDF cosine (word 1-2grams, 80k features) vs the nearest training row.",
    }

    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "leakage.json").write_text(json.dumps(leakage, indent=2, ensure_ascii=False))
    (reports / "baseline_tfidf.json").write_text(json.dumps({"model": "tfidf_logistic_regression", **scored}, indent=2))
    pred_path = reports / "preds_tfidf.jsonl"
    with pred_path.open("w") as f:
        for row in tfidf_preds:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    b = scored["binary"]
    print(
        json.dumps(
            {
                "tfidf_binary": {
                    "accuracy": round(b["accuracy"], 4),
                    "phish_p": round(b["phish_precision"], 4),
                    "phish_r": round(b["phish_recall"], 4),
                    "phish_f1": round(b["phish_f1"], 4),
                    "fpr_benign": round(b["false_positive_rate_benign"], 4),
                    "n_test": b["n"],
                },
                "leakage": {
                    "exact_groups": leakage["exact_normalized_duplicates_test_in_train"],
                    "exact_test_rows": leakage["exact_duplicate_test_rows"],
                    "near": counts,
                    "max_cosine_max": leakage["max_cosine_stats"]["max"],
                },
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
