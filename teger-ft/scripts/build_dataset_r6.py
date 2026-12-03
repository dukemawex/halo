#!/usr/bin/env python3
"""Build the round-6 train mix (light continue from R5 ckpt-159).

Sample 4000 R3 SFT rows (seed 42) so the job stays inside the ~$4-5 budget.
Replay R4 gold x2 with SYSTEM_PROMPT_EXTENDED (official-alert FPR).
Replay R5 SOC gold x3 recoded with the updated SYSTEM_PROMPT_SOC (closed
verdict enum + rebalanced door wording).
Add packed R6 gold x3 (official/non-English benign + one_way SOC).
Add 3600 general-replay SFT (GSM8K/ARC train + unused Dolly) already packed
with the general_standard eval system prompt.
Official / gold_test_r2 / ood_hard / soc_agentic / general eval / real-world
test never enter train.
"""
from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from schema import SYSTEM_PROMPT_EXTENDED, SYSTEM_PROMPT_SOC, Record  # noqa: E402

SEED = 42
OUT = ROOT / "data" / "processed_r6"
R3_SFT = ROOT / "data" / "processed_r3" / "train.jsonl"
R3_RAW = ROOT / "data" / "processed_r3" / "train.raw.jsonl"
R4_GOLD = ROOT / "data" / "r4_gold" / "r4_gold.raw.jsonl"
R5_GOLD = ROOT / "data" / "r5_soc" / "r5_soc_gold.raw.jsonl"
R6_GOLD = ROOT / "data" / "r6" / "gold" / "r6_gold.raw.jsonl"
GENERAL_SFT = ROOT / "data" / "r6" / "general_replay" / "general_replay.sft.jsonl"
R3_SAMPLE = 4000
R4_GOLD_REPEAT = 2
R5_GOLD_REPEAT = 3
R6_GOLD_REPEAT = 3
MAX_EXPL = 320
WS = re.compile(r"\s+")
SENT = re.compile(r"(?<=[.!?])\s+")


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def shorten_explanation(text: str, max_chars: int = MAX_EXPL) -> str:
    t = " ".join((text or "").split())
    if len(t) <= max_chars:
        return t
    parts = SENT.split(t)
    out = parts[0]
    if len(parts) > 1 and len(out) + 1 + len(parts[1]) <= max_chars:
        out = (out + " " + parts[1]).strip()
    if len(out) > max_chars:
        out = out[: max_chars - 1].rsplit(" ", 1)[0].rstrip(".,;") + "."
    return out


def to_sft_extended(row: dict) -> dict:
    rec = Record(
        id=str(row["id"]),
        source=str(row.get("source") or "openai-synthetic:r6"),
        license=str(row.get("license") or "synthetic-generated-for-halo-ft-hf-train"),
        channel=str(row.get("channel") or "email"),
        text=row["text"],
        label=str(row["label"]),
        tactics=list(row.get("tactics") or ["none"]),
        explanation=shorten_explanation(row.get("explanation") or ""),
        label_source=str(row.get("label_source") or "openai_synthetic_gold"),
        split="train",
        extra={"language": row.get("language"), "slices": row.get("slices") or [], "theme": row.get("theme"), "prompt": "SYSTEM_PROMPT_EXTENDED"},
    )
    errs = rec.validate()
    if errs:
        raise ValueError(f"{rec.id}: {errs}")
    sft = rec.to_sft()
    sft["messages"][0] = {"role": "system", "content": SYSTEM_PROMPT_EXTENDED}
    sft["prompt_variant"] = "extended"
    return sft


def to_sft_soc(row: dict) -> dict:
    rec = Record(
        id=str(row["id"]),
        source=str(row.get("source") or "openai-synthetic:r6_soc"),
        license=str(row.get("license") or "synthetic-generated-for-halo-ft-hf-train"),
        channel=str(row.get("channel") or "alert"),
        text=row["text"],
        label=str(row["label"]),
        tactics=list(row.get("tactics") or ["none"]),
        explanation=shorten_explanation(row.get("explanation") or ""),
        label_source=str(row.get("label_source") or "synthetic_gold_soc"),
        split="train",
        extra={
            "language": row.get("language"),
            "slices": row.get("slices") or [],
            "theme": row.get("theme"),
            "task": row.get("task"),
            "triage": row.get("triage") or {},
            "prompt": "SYSTEM_PROMPT_SOC",
        },
    )
    errs = rec.validate()
    if errs:
        raise ValueError(f"{rec.id}: {errs}")
    sft = rec.to_sft()
    sft["messages"][0] = {"role": "system", "content": SYSTEM_PROMPT_SOC}
    payload = {
        "label": rec.label,
        "tactics": rec.tactics,
        "explanation": rec.explanation.strip(),
        "task": row.get("task") or "detection_triage",
        "triage": row.get("triage") or {},
    }
    sft["messages"][2] = {"role": "assistant", "content": json.dumps(payload, ensure_ascii=False)}
    sft["prompt_variant"] = "soc"
    sft["task"] = payload["task"]
    return sft


def repeat_sft(rows: list[dict], times: int) -> list[dict]:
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


def main() -> int:
    rng = random.Random(SEED)
    r3 = load_jsonl(R3_SFT)
    r4_gold = load_jsonl(R4_GOLD)
    r5_gold = load_jsonl(R5_GOLD)
    r6_gold = load_jsonl(R6_GOLD)
    general = load_jsonl(GENERAL_SFT)
    if not r3:
        raise SystemExit(f"missing {R3_SFT}")
    if not r4_gold:
        raise SystemExit(f"missing {R4_GOLD}")
    if not r5_gold:
        raise SystemExit(f"missing {R5_GOLD}")
    if not r6_gold:
        raise SystemExit(f"missing packed R6 gold at {R6_GOLD}")
    if not general:
        raise SystemExit(f"missing {GENERAL_SFT}")

    if len(r3) > R3_SAMPLE:
        r3_sample = rng.sample(r3, R3_SAMPLE)
    else:
        r3_sample = list(r3)

    r4_sft = [to_sft_extended(r) for r in r4_gold]
    r6_det = [r for r in r6_gold if not r.get("task")]
    r6_soc = [r for r in r6_gold if r.get("task")]
    r6_det_sft = [to_sft_extended(r) for r in r6_det]
    r5_sft = [to_sft_soc(r) for r in r5_gold]
    r6_soc_sft = [to_sft_soc(r) for r in r6_soc]

    train = (
        r3_sample
        + repeat_sft(r4_sft, R4_GOLD_REPEAT)
        + repeat_sft(r5_sft, R5_GOLD_REPEAT)
        + repeat_sft(r6_det_sft, R6_GOLD_REPEAT)
        + repeat_sft(r6_soc_sft, R6_GOLD_REPEAT)
        + list(general)
    )
    rng.shuffle(train)
    OUT.mkdir(parents=True, exist_ok=True)
    write_jsonl(OUT / "train.jsonl", train)
    write_jsonl(OUT / "r4_gold.unique.sft.jsonl", r4_sft)
    write_jsonl(OUT / "r5_soc_gold.unique.sft.jsonl", r5_sft)
    write_jsonl(OUT / "r6_gold.unique.sft.jsonl", r6_det_sft + r6_soc_sft)

    r3_raw = load_jsonl(R3_RAW)
    # raw dump for audit (sample ids only for r3)
    r3_ids = {r.get("id") for r in r3_sample}
    r3_raw_s = [r for r in r3_raw if r.get("id") in r3_ids]
    write_jsonl(OUT / "train.raw.jsonl", r3_raw_s + r4_gold + r5_gold + r6_gold)

    def src_count(rows):
        c = Counter()
        for r in rows:
            c[r.get("prompt_variant") or r.get("task") or r.get("label") or "other"] += 1
        return dict(c)

    stats = {
        "seed": SEED,
        "r3_sft_replay": len(r3_sample),
        "r3_sft_available": len(r3),
        "r4_gold_unique": len(r4_sft),
        "r4_gold_repeated": len(r4_sft) * R4_GOLD_REPEAT,
        "r5_soc_unique": len(r5_sft),
        "r5_soc_repeated": len(r5_sft) * R5_GOLD_REPEAT,
        "r6_gold_detection_unique": len(r6_det_sft),
        "r6_gold_soc_unique": len(r6_soc_sft),
        "r6_gold_repeated": (len(r6_det_sft) + len(r6_soc_sft)) * R6_GOLD_REPEAT,
        "general_replay": len(general),
        "train_total": len(train),
        "mix_keys": src_count(train),
        "realworld_test_in_train": False,
    }
    (OUT / "mix_stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
