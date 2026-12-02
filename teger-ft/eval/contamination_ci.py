#!/usr/bin/env python3
"""Near-duplicate contamination (exact, template, char/word TF-IDF) and bootstrap CIs."""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))
from metrics import score_predictions  # noqa: E402

SEED = 42
WS = re.compile(r"\s+")
URL = re.compile(r"https?://\S+|www\.\S+", re.I)
EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\b")
NUM = re.compile(r"\b\d+\b")


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def norm_ws(s: str) -> str:
    return WS.sub(" ", (s or "").strip().lower())


def template_key(s: str) -> str:
    t = norm_ws(s)
    t = URL.sub(" URL ", t)
    t = EMAIL.sub(" EMAIL ", t)
    t = NUM.sub(" NUM ", t)
    return WS.sub(" ", t).strip()


def max_cosine(test_texts: list[str], train_texts: list[str], *, analyzer: str, ngram, max_features=80_000, step=256) -> np.ndarray:
    if not test_texts or not train_texts:
        return np.zeros(len(test_texts), dtype=np.float64)
    vec = TfidfVectorizer(analyzer=analyzer, ngram_range=ngram, min_df=1, max_features=max_features)
    mat = vec.fit_transform(train_texts + test_texts)
    x_tr, x_te = mat[: len(train_texts)], mat[len(train_texts) :]
    out = np.zeros(len(test_texts), dtype=np.float64)
    for start in range(0, len(test_texts), step):
        sl = slice(start, min(start + step, len(test_texts)))
        sims = cosine_similarity(x_te[sl], x_tr)
        out[sl] = sims.max(axis=1)
    return out


def partner_ids(test_texts, train_ids, train_texts, scores, thresh: float) -> list[dict]:
    # For flagged items, also record the best train id (recompute small blocks only if needed).
    # We'll fill partners in a second pass for flagged only, cheap enough if we store train matrix... skip partner
    # for the main counts; optional examples use argmax in a later targeted fit.
    return []


def describe(scores: np.ndarray, thresholds=(1.0, 0.99, 0.95, 0.90, 0.85)) -> dict:
    s = np.asarray(scores, dtype=np.float64)
    out = {
        "n": int(len(s)),
        "mean": float(s.mean()) if len(s) else 0.0,
        "median": float(np.median(s)) if len(s) else 0.0,
        "p90": float(np.quantile(s, 0.90)) if len(s) else 0.0,
        "p95": float(np.quantile(s, 0.95)) if len(s) else 0.0,
        "p99": float(np.quantile(s, 0.99)) if len(s) else 0.0,
        "max": float(s.max()) if len(s) else 0.0,
        "counts": {},
    }
    for t in thresholds:
        out["counts"][f"ge_{t}"] = int((s >= t).sum())
    return out


def scan_pair(train_rows: list[dict], test_rows: list[dict], label: str) -> dict:
    train_ids = [r["id"] for r in train_rows]
    test_ids = [r["id"] for r in test_rows]
    tr_norm = [norm_ws(r["text"]) for r in train_rows]
    te_norm = [norm_ws(r["text"]) for r in test_rows]
    tr_tmpl = [template_key(r["text"]) for r in train_rows]
    te_tmpl = [template_key(r["text"]) for r in test_rows]
    train_norm_set = set(tr_norm)
    train_tmpl_set = set(tr_tmpl)
    exact = [test_ids[i] for i, t in enumerate(te_norm) if t and t in train_norm_set]
    templ = [test_ids[i] for i, t in enumerate(te_tmpl) if t and t in train_tmpl_set]
    char_s = max_cosine(te_norm, tr_norm, analyzer="char", ngram=(3, 5))
    word_s = max_cosine(te_norm, tr_norm, analyzer="word", ngram=(1, 2))
    # long-text only
    long_idx = [i for i, r in enumerate(test_rows) if len(norm_ws(r["text"])) >= 80]
    char_long = char_s[long_idx] if long_idx else np.array([])
    word_long = word_s[long_idx] if long_idx else np.array([])
    # examples for char >= 0.95
    examples = []
    flagged_95 = [i for i, s in enumerate(char_s) if s >= 0.95]
    # recover best train partner for up to 12 examples
    if flagged_95:
        vec = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1, max_features=80_000)
        mat = vec.fit_transform(tr_norm + [te_norm[i] for i in flagged_95])
        x_tr, x_te = mat[: len(tr_norm)], mat[len(tr_norm) :]
        sims = cosine_similarity(x_te, x_tr)
        for k, i in enumerate(flagged_95[:12]):
            j = int(sims[k].argmax())
            examples.append(
                {
                    "cosine": float(sims[k, j]),
                    "test_id": test_ids[i],
                    "train_id": train_ids[j],
                    "test_label": test_rows[i].get("label"),
                    "train_label": train_rows[j].get("label"),
                    "test_source": (test_rows[i].get("source") or "")[:80],
                    "train_source": (train_rows[j].get("source") or "")[:80],
                    "test_preview": te_norm[i][:160],
                    "train_preview": tr_norm[j][:160],
                    "label_conflict": test_rows[i].get("label") != train_rows[j].get("label"),
                }
            )
    return {
        "pair": label,
        "n_train": len(train_rows),
        "n_test": len(test_rows),
        "exact_normalized_test_ids": exact,
        "n_exact_normalized": len(exact),
        "template_key_test_ids": templ,
        "n_template_key": len(templ),
        "char_3_5gram": describe(char_s),
        "char_3_5gram_len_ge_80": describe(char_long),
        "word_1_2gram": describe(word_s),
        "word_1_2gram_len_ge_80": describe(word_long),
        "flagged_char_ge_0.95_ids": [test_ids[i] for i, s in enumerate(char_s) if s >= 0.95],
        "flagged_char_ge_0.99_ids": [test_ids[i] for i, s in enumerate(char_s) if s >= 0.99],
        "examples_char_ge_0.95": examples,
    }


def brief(scored: dict) -> dict:
    b, fmt, tac = scored["binary"], scored["format"], scored["tactics"]
    return {
        "n": scored.get("n_gold"),
        "accuracy": b["accuracy"],
        "phish_precision": b["phish_precision"],
        "phish_recall": b["phish_recall"],
        "phish_f1": b["phish_f1"],
        "false_positive_rate_benign": b["false_positive_rate_benign"],
        "format_valid_rate": fmt["format_valid_rate"],
        "tactic_set_micro_f1": tac["tactic_set_micro"]["f1"],
    }


def bootstrap_ci(golds: list[dict], preds: list[dict], n_boot=2000, seed=SEED) -> dict:
    by_id = {p["id"]: p for p in preds}
    aligned_g, aligned_p = [], []
    for g in golds:
        if g["id"] in by_id:
            aligned_g.append(g)
            aligned_p.append(by_id[g["id"]])
    n = len(aligned_g)
    rng = np.random.default_rng(seed)
    keys = ["phish_f1", "phish_precision", "phish_recall", "accuracy", "false_positive_rate_benign", "tactic_set_micro_f1"]
    buckets = {k: [] for k in keys}
    idx = np.arange(n)
    for _ in range(n_boot):
        take = rng.integers(0, n, size=n)
        gs = [aligned_g[i] for i in take]
        ps = [aligned_p[i] for i in take]
        sc = brief(score_predictions(gs, ps))
        for k in keys:
            buckets[k].append(sc[k])
    point = brief(score_predictions(aligned_g, aligned_p))
    out = {"n": n, "n_boot": n_boot, "seed": seed, "point": point, "ci95": {}}
    for k in keys:
        arr = np.asarray(buckets[k], dtype=np.float64)
        lo, hi = np.quantile(arr, [0.025, 0.975])
        out["ci95"][k] = {"lo": float(lo), "hi": float(hi), "mean_boot": float(arr.mean())}
    return out


def main() -> int:
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    train = load_jsonl(ROOT / "data/processed_r3/train.raw.jsonl")
    # unique by id (no dolly needed for phishing contamination)
    train_phish = [r for r in train if r.get("label") in {"phish", "benign"}]
    train_gold = [r for r in train_phish if "openai_synthetic_gold" in str(r.get("label_source") or "")]
    test = load_jsonl(ROOT / "data/processed/test.raw.jsonl")
    gold = load_jsonl(ROOT / "data/processed_r2/gold_test_r2.raw.jsonl")

    print("scanning train vs original test...", flush=True)
    s_test = scan_pair(train_phish, test, "r3_train_raw vs original_test")
    print("scanning train vs gold_test_r2...", flush=True)
    s_gold = scan_pair(train_phish, gold, "r3_train_raw vs gold_test_r2")
    print("scanning gold-author train vs gold_test_r2...", flush=True)
    s_author = scan_pair(train_gold, gold, "r3_openai_gold_train vs gold_test_r2")

    # clean subsets
    drop_test_95 = set(s_test["flagged_char_ge_0.95_ids"]) | set(s_test["exact_normalized_test_ids"])
    drop_test_99 = set(s_test["flagged_char_ge_0.99_ids"]) | set(s_test["exact_normalized_test_ids"])
    drop_gold_95 = set(s_gold["flagged_char_ge_0.95_ids"]) | set(s_gold["exact_normalized_test_ids"])
    drop_gold_99 = set(s_gold["flagged_char_ge_0.99_ids"]) | set(s_gold["exact_normalized_test_ids"])

    pred_map = {
        "lora_r3_ckpt258": {
            "original": reports / "metrics_r3_original_test.jsonl",
            "gold": reports / "metrics_r3_gold_test_r2.jsonl",
        },
        "lora_r1_ckpt306": {
            "original": reports / "eval_raw/eval/metrics_lora_ckpt306.jsonl",
            "gold": reports / "eval_r2_raw/eval_r2/metrics_ckpt306_gold_test_r2.jsonl",
        },
        "zero_shot_qwen3_4b": {
            "original": reports / "eval_raw/eval/metrics_zero_shot.jsonl",
            "gold": reports / "eval_r2_raw/eval_r2/metrics_zero_shot_gold_test_r2.jsonl",
        },
        "lora_r2_tok768": {
            "original": reports / "metrics_r2_original_test_tok768.jsonl",
            "gold": reports / "eval_r2_raw/eval_r2/metrics_r2_gold_test_r2.jsonl",
        },
        "tfidf_r3": {
            "original": reports / "preds_tfidf_r3_original_test.jsonl",
            "gold": reports / "preds_tfidf_r3_gold_test_r2.jsonl",
        },
    }

    metrics = {}
    for name, paths in pred_map.items():
        metrics[name] = {}
        if paths["original"].exists():
            preds = load_jsonl(paths["original"])
            metrics[name]["original_full"] = bootstrap_ci(test, preds)
            clean = [g for g in test if g["id"] not in drop_test_95]
            metrics[name]["original_clean_char95"] = bootstrap_ci(clean, preds)
            clean99 = [g for g in test if g["id"] not in drop_test_99]
            metrics[name]["original_clean_char99"] = bootstrap_ci(clean99, preds)
            print(name, "original full F1", metrics[name]["original_full"]["point"]["phish_f1"],
                  "CI", metrics[name]["original_full"]["ci95"]["phish_f1"], flush=True)
        if paths["gold"].exists():
            preds = load_jsonl(paths["gold"])
            metrics[name]["gold_full"] = bootstrap_ci(gold, preds)
            clean = [g for g in gold if g["id"] not in drop_gold_95]
            metrics[name]["gold_clean_char95"] = bootstrap_ci(clean, preds)
            print(name, "gold full F1", metrics[name]["gold_full"]["point"]["phish_f1"],
                  "CI", metrics[name]["gold_full"]["ci95"]["phish_f1"], flush=True)

    report = {
        "seed": SEED,
        "method": (
            "Exact whitespace/case-normalized overlap; template-key overlap (URLs, emails, numbers folded); "
            "TF-IDF cosine on char 3-5grams and word 1-2grams. A test item is flagged at char cosine >= 0.95 "
            "(or exact normalized match). Bootstrap 95% CIs use 2000 resamples of (gold, pred) pairs, seed 42."
        ),
        "contamination": {
            "original_test": s_test,
            "gold_test_r2": s_gold,
            "same_author_gold": s_author,
        },
        "clean_subset_sizes": {
            "original_full": len(test),
            "original_drop_char95": len(drop_test_95),
            "original_clean_char95": len(test) - len(drop_test_95),
            "original_drop_char99": len(drop_test_99),
            "original_clean_char99": len(test) - len(drop_test_99),
            "gold_full": len(gold),
            "gold_drop_char95": len(drop_gold_95),
            "gold_clean_char95": len(gold) - len(drop_gold_95),
            "gold_drop_char99": len(drop_gold_99),
            "gold_clean_char99": len(gold) - len(drop_gold_99),
        },
        "metrics_with_ci": metrics,
        "interpretation": (
            "Exact normalized duplicates should be zero by construction. Template-key hits and high char cosine "
            "usually mean a shared email/URL template with a different host, greeting, or id — not a copied record. "
            "gold_test_r2 was written by the same gpt-4.1-mini pipeline as the R2/R3 gold train, so even with low "
            "text overlap it is same-author / in-generator-distribution, not a fully independent gold source."
        ),
    }
    # drop bulky id lists from the top-level file? keep them, useful.
    out = reports / "contamination_ci.json"
    out.write_text(json.dumps(report, indent=2))
    print("wrote", out)
    print("clean sizes", report["clean_subset_sizes"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
