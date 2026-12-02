#!/usr/bin/env python3
"""Build a licence-clean OOD phishing/spam set from Apache SpamAssassin (Apache-2.0).

SpamAssassin is not one of the four sources inside ealvaradob/phishing-dataset
(the Enron/Kaggle mail set, Mendeley SMS, Kaggle URLs, Mendeley websites).
We still drop any item with char 3-5gram TF-IDF cosine >= 0.95 against R3 train.
"""
from __future__ import annotations

import ast
import json
import random
import re
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "ood_spamassassin.jsonl"
SEED = 42
TARGET_PER_CLASS = 200
CHAR_DROP = 0.95
WS = re.compile(r"\s+")
HEADER_SPLIT = re.compile(r"\n\s*\n", re.M)


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def norm_ws(s: str) -> str:
    return WS.sub(" ", (s or "").strip().lower())



def decode_data(raw) -> str:
    if raw is None:
        return ""
    if not isinstance(raw, str):
        raw = str(raw)
    s = raw
    try:
        obj = ast.literal_eval(s)
        if isinstance(obj, (list, tuple)):
            s = "\n".join(str(x) for x in obj)
        elif isinstance(obj, str):
            s = obj
    except Exception:
        # already plain text
        s = raw
    return s.replace("\\t", "\t")


def extract_body(raw: str) -> str:
    """Prefer body after headers; fall back to the full text."""
    if not raw:
        return ""
    # common column may already be subject+body
    parts = HEADER_SPLIT.split(raw, maxsplit=1)
    if len(parts) == 2 and len(parts[1].strip()) >= 40:
        # keep a Subject line if present
        subj = ""
        for ln in parts[0].splitlines():
            if ln.lower().startswith("subject:"):
                subj = ln.split(":", 1)[1].strip()
                break
        body = parts[1].strip()
        return (f"Subject: {subj}\n\n{body}" if subj else body).strip()
    return raw.strip()


def max_cosine(test_texts, train_texts, step=256) -> np.ndarray:
    vec = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1, max_features=80_000)
    mat = vec.fit_transform(list(train_texts) + list(test_texts))
    x_tr, x_te = mat[: len(train_texts)], mat[len(train_texts) :]
    out = np.zeros(len(test_texts), dtype=np.float64)
    for start in range(0, len(test_texts), step):
        sl = slice(start, min(start + step, len(test_texts)))
        out[sl] = cosine_similarity(x_te[sl], x_tr).max(axis=1)
    return out


def main() -> int:
    from datasets import load_dataset

    ds = load_dataset("bvk/SpamAssassin-spam", split="train")
    print("spamassassin columns", ds.column_names, "n", len(ds))
    print("features", ds.features)
    # print one example keys
    ex0 = ds[0]
    print({k: (type(v).__name__, str(v)[:160]) for k, v in ex0.items()})

    # infer text / label columns
    cols = set(ds.column_names)
    text_col = next((c for c in ("text", "data", "body", "email", "message", "content", "Contents", "combined") if c in cols), None)
    if text_col is None:
        # maybe subject+contents already merged under a long name
        for c in ds.column_names:
            if "content" in c.lower() or "text" in c.lower() or "message" in c.lower() or "body" in c.lower() or "combined" in c.lower():
                text_col = c
                break
    label_col = next((c for c in ("label", "Label", "class", "spam", "is_spam", "category") if c in cols), None)
    if text_col is None or label_col is None:
        raise SystemExit(f"cannot infer columns from {ds.column_names}")
    print("using", text_col, label_col)

    # inspect label values
    from collections import Counter

    labs = [ds[i][label_col] for i in range(min(len(ds), 2000))]
    print("label sample counts", Counter(map(str, labs)))

    rows = []
    for i, ex in enumerate(ds):
        raw = decode_data(ex.get(text_col) or "")
        text = extract_body(raw)
        # also try subject column
        for sc in ("subject", "Subject"):
            if sc in ex and ex[sc] and "Subject:" not in text[:40]:
                text = f"Subject: {ex[sc]}\n\n{text}"
                break
        text = text.strip()
        if len(text) < 40:
            continue
        lab_raw = ex[label_col]
        s = str(lab_raw).strip().lower()
        if s in {"1", "spam", "phish", "phishing", "true", "yes"}:
            label = "phish"
        elif s in {"0", "ham", "benign", "legit", "legitimate", "false", "no"}:
            label = "benign"
        else:
            continue
        rows.append({"i": i, "text": text[:8000], "label": label})

    print("usable rows", len(rows), "phish", sum(r["label"]=="phish" for r in rows), "benign", sum(r["label"]=="benign" for r in rows))

    train = load_jsonl(ROOT / "data/processed_r3/train.raw.jsonl")
    train_phish = [r for r in train if r.get("label") in {"phish", "benign"}]
    tr_norm = [norm_ws(r["text"]) for r in train_phish]
    te_norm = [norm_ws(r["text"]) for r in rows]
    print("scoring near-dup vs", len(tr_norm), "train ...", flush=True)
    sims = max_cosine(te_norm, tr_norm)
    kept_by = {"phish": [], "benign": []}
    dropped = 0
    for r, s in zip(rows, sims):
        r["max_char_cosine_vs_train"] = float(s)
        if s >= CHAR_DROP:
            dropped += 1
            continue
        kept_by[r["label"]].append(r)
    print("dropped near-dup", dropped, "kept phish", len(kept_by["phish"]), "kept benign", len(kept_by["benign"]))

    rng = random.Random(SEED)
    chosen = []
    for lab in ("phish", "benign"):
        pool = kept_by[lab]
        rng.shuffle(pool)
        take = pool[:TARGET_PER_CLASS]
        print(f"sampled {lab}: {len(take)} / {len(pool)}")
        chosen.extend(take)

    # stable id order: by original index
    chosen.sort(key=lambda r: r["i"])
    out_rows = []
    for r in chosen:
        out_rows.append(
            {
                "id": f"sa-{r['i']:05d}",
                "source": "bvk/SpamAssassin-spam (Apache SpamAssassin public corpus)",
                "license": "Apache-2.0",
                "channel": "email",
                "text": r["text"],
                "label": r["label"],
                "tactics": ["unknown"] if r["label"] == "phish" else ["none"],
                "explanation": "Apache SpamAssassin public-corpus label (spam mapped to phish, ham to benign). No tactic gold.",
                "label_source": "spamassassin_public_corpus",
                "split": "ood",
                "extra": {"origin_index": r["i"], "max_char_cosine_vs_r3_train": r["max_char_cosine_vs_train"]},
            }
        )
    def _dump(obj: dict) -> str:
        s = json.dumps(obj, ensure_ascii=False)
        for ch in ("\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"):
            s = s.replace(ch, " ")
        return s

    OUT.write_text("\n".join(_dump(x) for x in out_rows) + "\n")
    meta = {

        "seed": SEED,
        "source": "bvk/SpamAssassin-spam",
        "license": "Apache-2.0",
        "n": len(out_rows),
        "n_phish": sum(x["label"]=="phish" for x in out_rows),
        "n_benign": sum(x["label"]=="benign" for x in out_rows),
        "dropped_char_cosine_ge_0.95": dropped,
        "target_per_class": TARGET_PER_CLASS,
        "note": (
            "Vintage ham/spam (early 2000s), not modern phishing. Used as a licence-clean, "
            "different-source distribution-shift test after dropping near-duplicates of R3 train. "
            "Spam is mapped to the phish label, which is an approximation."
        ),
    }
    (ROOT / "eval" / "ood_spamassassin_meta.json").write_text(json.dumps(meta, indent=2))
    print("wrote", OUT)
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
