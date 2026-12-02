#!/usr/bin/env python3
"""Build the round-2 train/val mix and a fresh gold test split.

The original processed/ test set is left untouched for apples-to-apples
comparison with round 1. New gold test IDs never appear in train or val.
"""
from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from schema import SYSTEM_PROMPT, Record  # noqa: E402
from taxonomy import TACTICS  # noqa: E402

SEED = 42
OUT = ROOT / "data" / "processed_r2"
R1 = ROOT / "data" / "processed"
GOLD_R2 = ROOT / "data" / "generated" / "gold_r2.jsonl"
DOLLY = ROOT / ".hf-cache/datasets--databricks--databricks-dolly-15k/snapshots/bdd27f4d94b9c1f951818a7da7fd7aeea5dbff1a/databricks-dolly-15k.jsonl"
FOCUS = [
    "attachment_lure",
    "trust_transfer",
    "pretexting",
    "context_injection",
    "autonomous_attack_agent",
    "malicious_agent_artifact",
    "agent_honeypot_deception",
    "prompt_injection_exfil",
    "agent_social_engineering",
]
WEAK_KEEP = 5000
DOLLY_N = 800
TEST_PER_FOCUS = 12
VAL_PER_FOCUS = 4
BENIGN_TEST = 24
BENIGN_VAL = 10
WS = re.compile(r"\s+")
URL = re.compile(r"https?://\S+|www\.\S+", re.I)
EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\b")
NUM = re.compile(r"\b\d+\b")
PRIORITY = {
    "openai_synthetic_gold_r2": 0,
    "openai_synthetic_gold_agent_threats": 1,
    "openai_synthetic_gold": 2,
    "advisory_grounded_synthetic": 3,
    "gold_binary+annotated_tactics": 4,
    "teger_gold": 0,
    "gold_binary+weak_tactics": 9,
}
GENERAL_SYSTEM = "You are a helpful assistant. Answer clearly and directly."


def norm_ws(s: str) -> str:
    return WS.sub(" ", (s or "").strip().lower())


def template_key(s: str) -> str:
    t = norm_ws(s)
    t = URL.sub(" URL ", t)
    t = EMAIL.sub(" EMAIL ", t)
    t = NUM.sub(" NUM ", t)
    return WS.sub(" ", t).strip()


def load_raw(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def to_record(row: dict) -> Record:
    return Record(
        id=str(row["id"]),
        source=str(row.get("source") or "unknown"),
        license=str(row.get("license") or "unknown"),
        channel=str(row.get("channel") or "email"),
        text=row["text"],
        label=str(row["label"]),
        tactics=list(row.get("tactics") or []),
        explanation=str(row.get("explanation") or ""),
        label_source=str(row.get("label_source") or "unknown"),
        split=str(row.get("split") or "train"),
        extra=row.get("extra") or {},
    )


def sft_tegger(row: dict) -> dict:
    rec = to_record(row)
    errs = rec.validate()
    if errs:
        raise ValueError(f"{rec.id}: {errs}")
    out = rec.to_sft()
    out["label_source"] = rec.label_source
    if row.get("primary_tactic"):
        out["primary_tactic"] = row["primary_tactic"]
    return out


def sft_general(row: dict) -> dict:
    user = row["text"].strip()
    return {
        "id": row["id"],
        "messages": [
            {"role": "system", "content": GENERAL_SYSTEM},
            {"role": "user", "content": user},
            {"role": "assistant", "content": row["explanation"].strip()},
        ],
        "source": row["source"],
        "license": row["license"],
        "channel": "synthetic",
        "label": "general",
        "tactics": [],
        "label_source": row["label_source"],
        "task": "general_sft",
    }


def load_gold_r2() -> list[dict]:
    rows = load_raw(GOLD_R2)
    # drop exact dups against original test (should be new, but be safe)
    orig_test = {norm_ws(r["text"]) for r in load_raw(R1 / "test.raw.jsonl")}
    orig_train = {norm_ws(r["text"]) for r in load_raw(R1 / "train.raw.jsonl")}
    orig_val = {norm_ws(r["text"]) for r in load_raw(R1 / "val.raw.jsonl")}
    blocked = orig_test | orig_train | orig_val
    kept = []
    for r in rows:
        if norm_ws(r["text"]) in blocked:
            continue
        # validate via Record
        rec = to_record(r)
        if rec.validate():
            continue
        kept.append(r)
    return kept


def split_gold(rows: list[dict], rng: random.Random) -> tuple[list[dict], list[dict], list[dict]]:
    by = defaultdict(list)
    for r in rows:
        key = r.get("primary_tactic") or (r["tactics"][0] if r.get("tactics") else "none")
        if r["label"] == "benign":
            key = "none"
        by[key].append(r)
    train, val, test = [], [], []
    leftovers = []
    for key, items in by.items():
        rng.shuffle(items)
        if key in FOCUS:
            n_test, n_val = TEST_PER_FOCUS, VAL_PER_FOCUS
        elif key == "none":
            n_test, n_val = BENIGN_TEST, BENIGN_VAL
        else:
            n_test, n_val = min(4, max(1, len(items) // 6)), min(2, max(0, len(items) // 10))
        if n_test + n_val >= len(items):
            # keep at least 2 for train if possible
            n_val = 0
            n_test = min(n_test, max(0, len(items) - 2)) if len(items) > 2 else min(n_test, len(items))
        for i, r in enumerate(items):
            if i < n_test:
                r = {**r, "split": "gold_test_r2"}
                test.append(r)
            elif i < n_test + n_val:
                r = {**r, "split": "val"}
                val.append(r)
            else:
                r = {**r, "split": "train"}
                train.append(r)
        if key in FOCUS or key == "none":
            leftovers.append((key, sum(1 for r in items if r.get("split") == "gold_test_r2"), len(items)))
    return train, val, test


def dedupe_and_subsample(rows: list[dict], rng: random.Random) -> tuple[list[dict], dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[template_key(r["text"]) or r["id"]].append(r)

    def best(items: list[dict]) -> dict:
        return min(items, key=lambda r: (PRIORITY.get(r.get("label_source"), 5), -len(r.get("text") or "")))

    after_template = [best(v) for v in groups.values()]
    n_template_dropped = len(rows) - len(after_template)

    # Near-dup collapse among weak, long texts (char 3-5gram cosine >= 0.95)
    weak_idx = [i for i, r in enumerate(after_template) if r.get("label_source") == "gold_binary+weak_tactics" and len(r.get("text") or "") >= 80]
    keep_mask = [True] * len(after_template)
    n_near = 0
    if len(weak_idx) >= 8:
        texts = [norm_ws(after_template[i]["text"]) for i in weak_idx]
        vec = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=2, max_features=80_000)
        x = vec.fit_transform(texts)
        n = len(weak_idx)
        drop: set[int] = set()
        kept_local: list[int] = []
        step = 256
        for start in range(0, n, step):
            cand = [j for j in range(start, min(start + step, n)) if j not in drop]
            if not cand:
                continue
            if kept_local:
                sims = cosine_similarity(x[cand], x[kept_local])
                still = []
                for k, j in enumerate(cand):
                    if float(sims[k].max()) >= 0.95:
                        drop.add(j)
                    else:
                        still.append(j)
                cand = still
            if not cand:
                continue
            inner = cosine_similarity(x[cand], x[cand])
            local_keep: list[int] = []
            for k, j in enumerate(cand):
                if any(inner[k, m] >= 0.95 for m in local_keep):
                    drop.add(j)
                else:
                    local_keep.append(k)
                    kept_local.append(j)
        for j in drop:
            keep_mask[weak_idx[j]] = False
        n_near = len(drop)
    after_near = [r for r, k in zip(after_template, keep_mask) if k]

    goldish = [r for r in after_near if r.get("label_source") != "gold_binary+weak_tactics"]
    weak = [r for r in after_near if r.get("label_source") == "gold_binary+weak_tactics"]
    n_weak_before = len(weak)
    if len(weak) > WEAK_KEEP:
        # stratify by (label, channel)
        buckets: dict[tuple, list[dict]] = defaultdict(list)
        for r in weak:
            buckets[(r.get("label"), r.get("channel"))].append(r)
        # proportional allocation
        kept_w: list[dict] = []
        total = len(weak)
        # first pass target
        targets = {k: max(1, int(round(WEAK_KEEP * len(v) / total))) for k, v in buckets.items()}
        # adjust to exact WEAK_KEEP
        while sum(targets.values()) > WEAK_KEEP:
            k = max(targets, key=targets.get)
            if targets[k] > 1:
                targets[k] -= 1
            else:
                break
        while sum(targets.values()) < WEAK_KEEP:
            k = max(buckets, key=lambda kk: len(buckets[kk]) - targets[kk])
            targets[k] += 1
        for k, items in buckets.items():
            rng.shuffle(items)
            kept_w.extend(items[: targets[k]])
        weak = kept_w
    kept = goldish + weak
    rng.shuffle(kept)
    stats = {
        "input": len(rows),
        "template_duplicate_dropped": n_template_dropped,
        "near_duplicate_weak_dropped": n_near,
        "weak_before_subsample": n_weak_before,
        "weak_kept": len(weak),
        "non_weak_kept": len(goldish),
        "output": len(kept),
    }
    return kept, stats


def load_dolly(rng: random.Random) -> list[dict]:
    if not DOLLY.exists():
        # search cache
        cands = list((ROOT / ".hf-cache").rglob("databricks-dolly-15k.jsonl"))
        path = cands[0] if cands else DOLLY
    else:
        path = DOLLY
    raw = load_raw(path)
    rng.shuffle(raw)
    out = []
    for i, r in enumerate(raw):
        instr = (r.get("instruction") or "").strip()
        ctx = (r.get("context") or "").strip()
        resp = (r.get("response") or "").strip()
        if len(instr) < 10 or len(resp) < 10:
            continue
        if len(instr) + len(ctx) + len(resp) > 6000:
            continue
        user = instr if not ctx else f"{instr}\n\nContext:\n{ctx}"
        out.append(
            {
                "id": f"dolly-{i:04d}",
                "source": "databricks/databricks-dolly-15k",
                "license": "CC-BY-SA-3.0",
                "channel": "synthetic",
                "text": user,
                "label": "general",
                "tactics": [],
                "explanation": resp,  # assistant target
                "label_source": "dolly15k_general_sft",
                "split": "train",
                "category": r.get("category"),
            }
        )
        if len(out) >= DOLLY_N:
            break
    return out


def main() -> int:
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)

    gold = load_gold_r2()
    g_train, g_val, g_test = split_gold(gold, rng)

    # Original train/val only (never original test, never new gold test)
    r1_train = load_raw(R1 / "train.raw.jsonl")
    r1_val = load_raw(R1 / "val.raw.jsonl")
    train_kept, train_stats = dedupe_and_subsample(r1_train, rng)
    val_kept, val_stats = dedupe_and_subsample(r1_val, rng)

    # Ensure no text overlap with new gold test
    test_norm = {norm_ws(r["text"]) for r in g_test}
    train_kept = [r for r in train_kept if norm_ws(r["text"]) not in test_norm]
    val_kept = [r for r in val_kept if norm_ws(r["text"]) not in test_norm]
    # also drop from train/val if exact match to original test (shouldn't happen)
    orig_test_norm = {norm_ws(r["text"]) for r in load_raw(R1 / "test.raw.jsonl")}
    train_kept = [r for r in train_kept if norm_ws(r["text"]) not in orig_test_norm]
    val_kept = [r for r in val_kept if norm_ws(r["text"]) not in orig_test_norm]

    dolly = load_dolly(rng)

    train_all = train_kept + g_train + dolly
    val_all = val_kept + g_val
    rng.shuffle(train_all)
    rng.shuffle(val_all)

    # Write raw + sft
    write_jsonl(OUT / "gold_test_r2.raw.jsonl", g_test)
    write_jsonl(OUT / "gold_test_r2.jsonl", [sft_tegger(r) for r in g_test])
    write_jsonl(OUT / "train.raw.jsonl", train_all)
    write_jsonl(OUT / "val.raw.jsonl", val_all)

    train_sft = []
    for r in train_all:
        if r.get("label_source") == "dolly15k_general_sft":
            train_sft.append(sft_general(r))
        else:
            train_sft.append(sft_tegger(r))
    val_sft = []
    for r in val_all:
        if r.get("label_source") == "dolly15k_general_sft":
            val_sft.append(sft_general(r))
        else:
            val_sft.append(sft_tegger(r))
    write_jsonl(OUT / "train.jsonl", train_sft)
    write_jsonl(OUT / "val.jsonl", val_sft)

    def counts(rows):
        prim = Counter()
        for r in rows:
            if r.get("label") == "general":
                continue
            p = r.get("primary_tactic")
            if not p:
                p = "none" if r.get("label") == "benign" else (r.get("tactics") or ["unknown"])[0]
            prim[p] += 1
        return {
            "n": len(rows),
            "by_label": dict(Counter(r.get("label") for r in rows)),
            "by_label_source": dict(Counter(r.get("label_source") for r in rows)),
            "by_primary_or_first_tactic": dict(prim),
        }

    focus_test = {s: 0 for s in FOCUS + ["none"]}
    for r in g_test:
        k = r.get("primary_tactic") or "none"
        if k in focus_test:
            focus_test[k] += 1
        elif r["label"] == "benign":
            focus_test["none"] += 1

    stats = {
        "seed": SEED,
        "original_test_frozen": str(R1 / "test.jsonl"),
        "n_original_test": sum(1 for _ in (R1 / "test.jsonl").open()),
        "gold_r2_loaded": len(gold),
        "gold_split": {"train": len(g_train), "val": len(g_val), "gold_test_r2": len(g_test)},
        "gold_test_focus_support": focus_test,
        "gold_test_min_focus_support": min(focus_test[s] for s in FOCUS),
        "train_dedupe": train_stats,
        "val_dedupe": val_stats,
        "dolly_n": len(dolly),
        "dolly_license": "CC-BY-SA-3.0",
        "train": counts(train_all),
        "val": counts(val_all),
        "gold_test_r2": counts(g_test),
        "notes": (
            "Original test split is frozen and not mixed into train. "
            "New gold_test_r2 IDs never appear in train/val. "
            "Weak-labeled train data is template-deduped, near-dup collapsed, then subsampled to "
            f"{WEAK_KEEP} rows. Dolly-15k ({DOLLY_N}) mixed in for general ability."
        ),
    }
    (OUT / "stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps({
        "gold_loaded": len(gold),
        "gold_test_focus_support": focus_test,
        "min_focus_test": stats["gold_test_min_focus_support"],
        "train": stats["train"]["n"],
        "val": stats["val"]["n"],
        "gold_test": len(g_test),
        "train_dedupe": train_stats,
        "dolly": len(dolly),
    }, indent=2))
    if stats["gold_test_min_focus_support"] < 10:
        print("WARNING: some focus tactics have <10 gold-test examples", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
