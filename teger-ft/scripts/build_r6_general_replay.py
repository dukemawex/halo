#!/usr/bin/env python3
"""Build GSM8K + ARC-Easy *train-split* SFT for R6 general-ability recovery.

Never includes general_standard (seed-42 test-split indices) or general_probe items.
User prompts match eval/build_general_standard.py. System prompt matches
run_judge_eval.py general scoring: "You are a helpful assistant. Follow the instructions exactly."
Also samples extra Dolly-15k rows not already used in R3/R4/R5 mixes.
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SEED = 42
N_GSM = 2000
N_ARC = 800
N_DOLLY = 800
OUT = ROOT / "data" / "r6" / "general_replay"
META_EVAL = ROOT / "eval" / "general_standard_meta.json"
PROBE = ROOT / "eval" / "general_probe.jsonl"
GENERAL_SYSTEM = "You are a helpful assistant. Follow the instructions exactly."
WS = re.compile(r"\s+")

# Prefer the project cache when present.
if (ROOT / ".hf-cache").exists():
    os.environ.setdefault("HF_HOME", str(ROOT / ".hf-cache"))
    os.environ.setdefault("HF_DATASETS_CACHE", str(ROOT / ".hf-cache"))


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def norm(s: str) -> str:
    return WS.sub(" ", (s or "").strip().lower())


def blocked_user_texts() -> set[str]:
    blocked = set()
    for p in [ROOT / "eval" / "general_standard.jsonl", PROBE]:
        for r in load_jsonl(p):
            blocked.add(norm(r.get("user") or r.get("text") or ""))
    return {b for b in blocked if b}


def existing_dolly_users() -> set[str]:
    texts = set()
    candidates = [
        ROOT / "data" / "processed_r3" / "train.raw.jsonl",
        ROOT / "data" / "processed_r4" / "dolly_r4_extra.raw.jsonl",
        ROOT / "data" / "processed_r5" / "dolly_r5_extra.raw.jsonl",
        ROOT / "data" / "processed_r5" / "train.raw.jsonl",
    ]
    for p in candidates:
        for r in load_jsonl(p):
            src = (r.get("source") or r.get("label_source") or "") + (r.get("id") or "")
            if "dolly" in src.lower() or r.get("label") == "general":
                texts.add(norm(r.get("text") or r.get("user") or ""))
    return {t for t in texts if t}


def gsm_final(answer: str) -> str:
    # Prefer the canonical #### tail already in GSM8K answers.
    return (answer or "").strip()


def main() -> int:
    from datasets import load_dataset

    blocked = blocked_user_texts()
    meta_eval = json.loads(META_EVAL.read_text())
    skip_gsm = set(meta_eval["gsm8k_indices"])
    skip_arc = set(meta_eval["arc_indices"])
    print(f"blocked eval user texts={len(blocked)} skip_gsm={len(skip_gsm)} skip_arc={len(skip_arc)}", flush=True)

    gsm = load_dataset("openai/gsm8k", "main", split="train")
    arc = load_dataset("allenai/ai2_arc", "ARC-Easy", split="train")
    print(f"gsm8k train={len(gsm)} arc-easy train={len(arc)}", flush=True)

    rng = random.Random(SEED)
    gsm_pool = [i for i in range(len(gsm)) if i not in skip_gsm]
    arc_pool = [i for i in range(len(arc)) if i not in skip_arc]
    rng.shuffle(gsm_pool)
    rng.shuffle(arc_pool)

    rows = []
    sft = []
    for idx in gsm_pool:
        ex = gsm[idx]
        q = (ex.get("question") or "").strip()
        a = gsm_final(ex.get("answer") or "")
        if len(q) < 20 or "####" not in a:
            continue
        user = (
            "Solve the following grade-school math problem. "
            "Show brief working, then put the final numeric answer on its own line as '#### <number>'.\n\n"
            + q
        )
        if norm(user) in blocked:
            continue
        rec = {
            "id": f"r6-gsm8k-train-{idx:05d}",
            "source": "openai/gsm8k",
            "license": "MIT",
            "channel": "synthetic",
            "text": user,
            "label": "general",
            "tactics": [],
            "explanation": a,
            "label_source": "gsm8k_train_sft",
            "category": "math_gsm8k",
            "origin_index": idx,
            "origin_split": "train",
        }
        rows.append(rec)
        sft.append(
            {
                "id": rec["id"],
                "messages": [
                    {"role": "system", "content": GENERAL_SYSTEM},
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": a},
                ],
                "source": rec["source"],
                "license": rec["license"],
                "channel": "synthetic",
                "label": "general",
                "tactics": [],
                "label_source": rec["label_source"],
                "task": "general_sft",
                "category": "math_gsm8k",
            }
        )
        if len(sft) >= N_GSM:
            break
    n_gsm = len(sft)
    print(f"kept gsm8k {n_gsm}", flush=True)

    n_arc = 0
    for idx in arc_pool:
        ex = arc[idx]
        q = (ex.get("question") or "").strip()
        choices = ex.get("choices") or {}
        labels = list(choices.get("label") or [])
        texts = list(choices.get("text") or [])
        gold = str(ex.get("answerKey") or "").strip().upper()
        if gold in {"1", "2", "3", "4"}:
            gold = "ABCD"[int(gold) - 1]
        lines = []
        gold_text = ""
        for lab, txt in zip(labels, texts):
            lab_s = str(lab).strip().upper()
            if lab_s in {"1", "2", "3", "4"}:
                lab_s = "ABCD"[int(lab_s) - 1]
            lines.append(f"{lab_s}. {txt}")
            if lab_s == gold:
                gold_text = str(txt)
        if not q or gold not in {"A", "B", "C", "D", "E"}:
            continue
        user = (
            "Answer the multiple-choice science question. "
            "Reply with a single letter (A, B, C, or D) on the first line, then a brief justification.\n\n"
            f"{q}\n\n" + "\n".join(lines)
        )
        if norm(user) in blocked:
            continue
        ans = f"{gold}\nThe correct choice is {gold}. {gold_text}".strip()
        rec = {
            "id": f"r6-arc-easy-train-{idx:05d}",
            "source": "allenai/ai2_arc",
            "license": "CC-BY-SA-4.0",
            "channel": "synthetic",
            "text": user,
            "label": "general",
            "tactics": [],
            "explanation": ans,
            "label_source": "arc_easy_train_sft",
            "category": "science_arc_easy",
            "origin_index": idx,
            "origin_split": "train",
        }
        rows.append(rec)
        sft.append(
            {
                "id": rec["id"],
                "messages": [
                    {"role": "system", "content": GENERAL_SYSTEM},
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": ans},
                ],
                "source": rec["source"],
                "license": rec["license"],
                "channel": "synthetic",
                "label": "general",
                "tactics": [],
                "label_source": rec["label_source"],
                "task": "general_sft",
                "category": "science_arc_easy",
            }
        )
        n_arc += 1
        if n_arc >= N_ARC:
            break
    print(f"kept arc-easy {n_arc}", flush=True)

    # Extra Dolly, same system prompt as eval
    dolly_used = existing_dolly_users() | blocked
    cands = list((ROOT / ".hf-cache").rglob("databricks-dolly-15k.jsonl"))
    n_dolly = 0
    if cands:
        raw = load_jsonl(cands[0])
        rng.shuffle(raw)
        for r in raw:
            instr = (r.get("instruction") or "").strip()
            ctx = (r.get("context") or "").strip()
            resp = (r.get("response") or "").strip()
            if len(instr) < 10 or len(resp) < 10:
                continue
            if len(instr) + len(ctx) + len(resp) > 6000:
                continue
            user = instr if not ctx else f"{instr}\n\nContext:\n{ctx}"
            if norm(user) in dolly_used:
                continue
            dolly_used.add(norm(user))
            rec = {
                "id": f"r6-dolly-{n_dolly:04d}",
                "source": "databricks/databricks-dolly-15k",
                "license": "CC-BY-SA-3.0",
                "channel": "synthetic",
                "text": user,
                "label": "general",
                "tactics": [],
                "explanation": resp,
                "label_source": "dolly15k_general_sft_r6",
                "category": r.get("category") or "dolly",
            }
            rows.append(rec)
            sft.append(
                {
                    "id": rec["id"],
                    "messages": [
                        {"role": "system", "content": GENERAL_SYSTEM},
                        {"role": "user", "content": user},
                        {"role": "assistant", "content": resp},
                    ],
                    "source": rec["source"],
                    "license": rec["license"],
                    "channel": "synthetic",
                    "label": "general",
                    "tactics": [],
                    "label_source": rec["label_source"],
                    "task": "general_sft",
                    "category": rec["category"],
                }
            )
            n_dolly += 1
            if n_dolly >= N_DOLLY:
                break
    print(f"kept dolly {n_dolly}", flush=True)

    OUT.mkdir(parents=True, exist_ok=True)
    write_jsonl(OUT / "general_replay.raw.jsonl", rows)
    write_jsonl(OUT / "general_replay.sft.jsonl", sft)
    stats = {
        "seed": SEED,
        "n_gsm8k_train": n_gsm,
        "n_arc_easy_train": n_arc,
        "n_dolly": n_dolly,
        "n_total": len(sft),
        "excluded_eval_gsm_indices": sorted(skip_gsm),
        "excluded_eval_arc_indices": sorted(skip_arc),
        "system_prompt": GENERAL_SYSTEM,
        "note": "Train splits only. general_standard uses gsm8k/arc TEST indices listed in general_standard_meta.json; those indices and all eval user texts were excluded.",
    }
    (OUT / "stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps({k: stats[k] for k in ("n_gsm8k_train", "n_arc_easy_train", "n_dolly", "n_total")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
