#!/usr/bin/env python3
"""Build the round-3 train/val mix.

Keeps full r1 weak train after template + near-dup collapse (NO 5k subsample).
Upweights existing r2 gold (4x) and new r3 targeted gold (3x).
Shortens Teger explanations so SFT targets stay compact.
Frozen: original test + gold_test_r2 IDs/texts never enter train or val.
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
from schema import Record  # noqa: E402
from taxonomy import TACTICS  # noqa: E402

SEED = 42
OUT = ROOT / "data" / "processed_r3"
R1 = ROOT / "data" / "processed"
R2 = ROOT / "data" / "processed_r2"
GOLD_R3 = ROOT / "data" / "generated" / "gold_r3_targeted.jsonl"
DOLLY_N = 400
R2_GOLD_REPEAT = 4
R3_GOLD_REPEAT = 3
MAX_EXPL = 240
WS = re.compile(r"\s+")
URL = re.compile(r"https?://\S+|www\.\S+", re.I)
EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\b")
NUM = re.compile(r"\b\d+\b")
SENT = re.compile(r"(?<=[.!?])\s+")
PRIORITY = {
    "openai_synthetic_gold_r3": 0,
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


def shorten_explanation(text: str, max_chars: int = MAX_EXPL) -> str:
    t = " ".join((text or "").split())
    if not t:
        return t
    if t.startswith("This looks like a routine, non-coercive message"):
        return "Routine, non-coercive message with no credential, payment-change, or rushed-click ask."
    if t.startswith("The source marks this as phishing, but the wording does not cleanly match"):
        return "Source-labeled phishing, but no single Teger tactic clearly applies."
    if t.startswith("This record is a URL labeled phishing"):
        return "Source-labeled phishing URL consistent with link_manipulation."
    t = re.sub(r"\s*\([^)]{20,}\)", "", t)
    t = t.replace("Cues drawn from:", "Cues:")
    t = " ".join(t.split())
    if len(t) <= max_chars:
        return t
    parts = SENT.split(t)
    out = parts[0]
    if len(parts) > 1 and len(out) + 1 + len(parts[1]) <= max_chars:
        out = (out + " " + parts[1]).strip()
    if len(out) > max_chars:
        out = out[: max_chars - 1].rsplit(" ", 1)[0].rstrip(".,;") + "."
    return out


def apply_shorten(row: dict) -> dict:
    row = dict(row)
    if row.get("label_source") != "dolly15k_general_sft":
        row["explanation"] = shorten_explanation(row.get("explanation") or "")
    return row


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


def sft_teger(row: dict) -> dict:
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


def blocked_keys(rows: list[dict]) -> set[str]:
    keys: set[str] = set()
    for r in rows:
        keys.add(norm_ws(r["text"]))
        keys.add(template_key(r["text"]))
        keys.add(str(r.get("id") or ""))
    return keys


def is_blocked(row: dict, blocked: set[str]) -> bool:
    return (
        norm_ws(row["text"]) in blocked
        or template_key(row["text"]) in blocked
        or str(row.get("id") or "") in blocked
    )


def near_dup_against(cands: list[dict], refs: list[dict], thresh: float = 0.92) -> set[int]:
    """Return indices of cands that are near-duplicates of refs (char 3-5gram)."""
    if not cands or not refs:
        return set()
    ref_texts = [norm_ws(r["text"]) for r in refs if len(r.get("text") or "") >= 40]
    cand_texts = [norm_ws(r["text"]) for r in cands]
    if not ref_texts:
        return set()
    vec = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1, max_features=80_000)
    mat = vec.fit_transform(ref_texts + cand_texts)
    x_ref, x_cand = mat[: len(ref_texts)], mat[len(ref_texts) :]
    drop: set[int] = set()
    step = 128
    for start in range(0, len(cands), step):
        sl = slice(start, min(start + step, len(cands)))
        sims = cosine_similarity(x_cand[sl], x_ref)
        for k, mx in enumerate(sims.max(axis=1)):
            if float(mx) >= thresh:
                drop.add(start + k)
    return drop


def dedupe_keep_all_weak(rows: list[dict]) -> tuple[list[dict], dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[template_key(r["text"]) or r["id"]].append(r)

    def best(items: list[dict]) -> dict:
        return min(items, key=lambda r: (PRIORITY.get(r.get("label_source"), 5), -len(r.get("text") or "")))

    after_template = [best(v) for v in groups.values()]
    n_template_dropped = len(rows) - len(after_template)

    weak_idx = [
        i
        for i, r in enumerate(after_template)
        if r.get("label_source") == "gold_binary+weak_tactics" and len(r.get("text") or "") >= 80
    ]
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
    kept = goldish + weak
    stats = {
        "input": len(rows),
        "template_duplicate_dropped": n_template_dropped,
        "near_duplicate_weak_dropped": n_near,
        "weak_kept": len(weak),
        "non_weak_kept": len(goldish),
        "output": len(kept),
        "subsampled": False,
    }
    return kept, stats


def load_dolly(rng: random.Random) -> list[dict]:
    cands = list((ROOT / ".hf-cache").rglob("databricks-dolly-15k.jsonl"))
    if not cands:
        raise FileNotFoundError("Dolly-15k jsonl not found under .hf-cache")
    raw = load_raw(cands[0])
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
                "id": f"dolly-r3-{i:04d}",
                "source": "databricks/databricks-dolly-15k",
                "license": "CC-BY-SA-3.0",
                "channel": "synthetic",
                "text": user,
                "label": "general",
                "tactics": [],
                "explanation": resp,
                "label_source": "dolly15k_general_sft",
                "split": "train",
                "category": r.get("category"),
            }
        )
        if len(out) >= DOLLY_N:
            break
    return out


def repeat_rows(rows: list[dict], times: int) -> list[dict]:
    if times <= 1:
        return list(rows)
    out = []
    for k in range(times):
        for r in rows:
            rr = dict(r)
            if k:
                rr["id"] = f"{r['id']}__rep{k+1}"
                rr["upweight"] = times
            out.append(rr)
    return out


def counts(rows: list[dict]) -> dict:
    src = Counter(r.get("label_source") for r in rows)
    lab = Counter(r.get("label") for r in rows)
    prim = Counter(
        r.get("primary_tactic") or ((r.get("tactics") or ["?"])[0] if r.get("tactics") else "none")
        for r in rows
    )
    return {"n": len(rows), "by_label": dict(lab), "by_source": dict(src), "by_primary_or_first_tactic": dict(prim)}


def main() -> int:
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)

    r1_train = load_raw(R1 / "train.raw.jsonl")
    r1_val = load_raw(R1 / "val.raw.jsonl")
    orig_test = load_raw(R1 / "test.raw.jsonl")
    gold_test = load_raw(R2 / "gold_test_r2.raw.jsonl")
    r2_train = load_raw(R2 / "train.raw.jsonl")
    r2_val = load_raw(R2 / "val.raw.jsonl")

    g_train = [r for r in r2_train if r.get("label_source") == "openai_synthetic_gold_r2"]
    g_val = [r for r in r2_val if r.get("label_source") == "openai_synthetic_gold_r2"]
    blocked = blocked_keys(orig_test + gold_test)
    if any(is_blocked(r, blocked) for r in g_train + g_val):
        raise SystemExit("gold_r2 train/val leaked into a frozen test set")
    gold_test_ids = {r["id"] for r in gold_test}
    if gold_test_ids & {r["id"] for r in g_train + g_val}:
        raise SystemExit("gold_test_r2 IDs found in r2 gold train/val")

    train_kept, train_stats = dedupe_keep_all_weak(r1_train)
    val_kept, val_stats = dedupe_keep_all_weak(r1_val)
    # safety: drop anything that collides with frozen tests
    train_kept = [r for r in train_kept if not is_blocked(r, blocked)]
    val_kept = [r for r in val_kept if not is_blocked(r, blocked)]

    r3_raw = load_raw(GOLD_R3) if GOLD_R3.exists() else []
    r3_ok = []
    n_block = 0
    for r in r3_raw:
        if is_blocked(r, blocked) or r.get("id") in gold_test_ids:
            n_block += 1
            continue
        r3_ok.append(r)
    drop_near = near_dup_against(r3_ok, gold_test + orig_test, thresh=0.92)
    r3_gold = [r for i, r in enumerate(r3_ok) if i not in drop_near]
    n_near_block = len(drop_near)

    dolly = load_dolly(rng)

    train_unique = [apply_shorten(r) for r in train_kept + g_train + r3_gold]
    val_unique = [apply_shorten(r) for r in val_kept + g_val]

    train_sft: list[dict] = []
    for r in [apply_shorten(x) for x in train_kept]:
        train_sft.append(sft_teger(r))
    train_sft.extend(sft_teger(r) for r in repeat_rows([apply_shorten(x) for x in g_train], R2_GOLD_REPEAT))
    train_sft.extend(sft_teger(r) for r in repeat_rows([apply_shorten(x) for x in r3_gold], R3_GOLD_REPEAT))
    train_sft.extend(sft_general(r) for r in dolly)
    rng.shuffle(train_sft)

    val_sft: list[dict] = []
    for r in [apply_shorten(x) for x in val_kept]:
        val_sft.append(sft_teger(r))
    val_sft.extend(sft_teger(apply_shorten(r)) for r in g_val)
    rng.shuffle(val_sft)

    # write unique raw (no repeats, no dolly in val raw; train raw includes unique gold + no repeats)
    write_jsonl(OUT / "train.raw.jsonl", train_unique + dolly)
    write_jsonl(OUT / "val.raw.jsonl", val_unique)
    write_jsonl(OUT / "train.jsonl", train_sft)
    write_jsonl(OUT / "val.jsonl", val_sft)
    # freeze copies of the two test sets used at eval for convenience
    write_jsonl(OUT / "gold_test_r2.raw.jsonl", gold_test)
    write_jsonl(OUT / "gold_test_r2.jsonl", load_raw(R2 / "gold_test_r2.jsonl"))

    asst_lens = [len(r["messages"][-1]["content"]) for r in train_sft if r.get("label") != "general"]
    asst_lens.sort()

    def pct(xs, q):
        return xs[int(q * (len(xs) - 1))] if xs else 0

    stats = {
        "seed": SEED,
        "original_test_frozen": str(R1 / "test.jsonl"),
        "gold_test_r2_frozen": str(R2 / "gold_test_r2.jsonl"),
        "n_original_test": len(orig_test),
        "n_gold_test_r2": len(gold_test),
        "gold_test_r2_ids_in_train": 0,
        "r2_gold_train": len(g_train),
        "r2_gold_val": len(g_val),
        "r2_gold_repeat": R2_GOLD_REPEAT,
        "r3_gold_loaded": len(r3_raw),
        "r3_gold_blocked_exact": n_block,
        "r3_gold_blocked_near": n_near_block,
        "r3_gold_train": len(r3_gold),
        "r3_gold_repeat": R3_GOLD_REPEAT,
        "r3_gold_by_primary": dict(Counter(r.get("primary_tactic") for r in r3_gold)),
        "train_dedupe": train_stats,
        "val_dedupe": val_stats,
        "dolly_n": len(dolly),
        "dolly_license": "CC-BY-SA-3.0",
        "train_sft_n": len(train_sft),
        "val_sft_n": len(val_sft),
        "train_unique_raw": counts(train_unique),
        "train_sft_sources": dict(Counter(r.get("label_source") for r in train_sft)),
        "val_unique_raw": counts(val_unique),
        "teger_assistant_chars_p50_p90_p99_max": [
            pct(asst_lens, 0.5),
            pct(asst_lens, 0.9),
            pct(asst_lens, 0.99),
            asst_lens[-1] if asst_lens else 0,
        ],
        "notes": (
            "Original test and gold_test_r2 are frozen. Weak r1 train is template-deduped "
            "and near-dup collapsed but NOT subsampled. r2 gold train is repeated "
            f"{R2_GOLD_REPEAT}x; new r3 targeted gold is repeated {R3_GOLD_REPEAT}x. "
            f"Dolly-15k slice is {DOLLY_N}. Explanations shortened to <= {MAX_EXPL} chars."
        ),
    }
    # verify no test id in train
    train_ids = {r["id"].split("__rep")[0] for r in train_sft}
    overlap = train_ids & gold_test_ids
    stats["gold_test_r2_ids_in_train"] = len(overlap)
    (OUT / "stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps({k: stats[k] for k in (
        "train_sft_n", "val_sft_n", "r2_gold_train", "r3_gold_train",
        "r3_gold_blocked_exact", "r3_gold_blocked_near", "dolly_n",
        "train_dedupe", "train_sft_sources", "teger_assistant_chars_p50_p90_p99_max",
        "r3_gold_by_primary", "gold_test_r2_ids_in_train",
    )}, indent=2))
    if overlap:
        print("ERROR: gold_test_r2 IDs leaked into train", file=sys.stderr)
        return 1
    if len(r3_gold) < 120:
        print(f"WARNING: only {len(r3_gold)} r3 gold rows kept", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
