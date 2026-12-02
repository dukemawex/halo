#!/usr/bin/env python3
"""Build the round-5 train mix.

Replay the full R3 SFT train.jsonl once (original baked prompts, including 400 Dolly).
Replay packed R4 gold once with SYSTEM_PROMPT_EXTENDED (lock official-alert FPR skill).
Add packed R5 SOC gold x4 with SYSTEM_PROMPT_SOC (optional triage fields).
Add 500 additional unique Dolly-15k items not already in the R3 or R4 Dolly slices.
Official test / gold_test_r2 / ood_hard / soc_agentic never enter train.
Warm-start will be from R4 ckpt-144 (Duke 22:56 WAT).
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
OUT = ROOT / "data" / "processed_r5"
R3_SFT = ROOT / "data" / "processed_r3" / "train.jsonl"
R3_RAW = ROOT / "data" / "processed_r3" / "train.raw.jsonl"
R4_GOLD = ROOT / "data" / "r4_gold" / "r4_gold.raw.jsonl"
R4_DOLLY = ROOT / "data" / "processed_r4" / "dolly_r4_extra.raw.jsonl"
R5_GOLD = ROOT / "data" / "r5_soc" / "r5_soc_gold.raw.jsonl"
R4_GOLD_REPEAT = 1
R5_GOLD_REPEAT = 4
EXTRA_DOLLY_N = 500
MAX_EXPL = 320
GENERAL_SYSTEM = "You are a helpful assistant. Answer clearly and directly."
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
        source=str(row.get("source") or "openai-synthetic:gpt-4o:r4_gold"),
        license=str(row.get("license") or "synthetic-generated-for-halo-ft-hf-train"),
        channel=str(row.get("channel") or "email"),
        text=row["text"],
        label=str(row["label"]),
        tactics=list(row.get("tactics") or ["none"]),
        explanation=shorten_explanation(row.get("explanation") or ""),
        label_source=str(row.get("label_source") or "openai_synthetic_gold_r4"),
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
        source=str(row.get("source") or "openrouter-synthetic:claude-sonnet-4.5:r5_soc"),
        license=str(row.get("license") or "synthetic-generated-for-halo-ft-hf-train"),
        channel=str(row.get("channel") or "alert"),
        text=row["text"],
        label=str(row["label"]),
        tactics=list(row.get("tactics") or ["none"]),
        explanation=shorten_explanation(row.get("explanation") or ""),
        label_source=str(row.get("label_source") or "claude_sonnet_4_5_synthetic_gold_r5"),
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
    # Keep core contract and add optional SOC fields in the assistant JSON.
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


def sft_general(row: dict) -> dict:
    return {
        "id": row["id"],
        "messages": [
            {"role": "system", "content": GENERAL_SYSTEM},
            {"role": "user", "content": row["text"].strip()},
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


def load_extra_dolly(existing_user_texts: set[str], n: int, rng: random.Random) -> list[dict]:
    cands = list((ROOT / ".hf-cache").rglob("databricks-dolly-15k.jsonl"))
    if not cands:
        raise FileNotFoundError("Dolly-15k jsonl not found under .hf-cache")
    raw = load_jsonl(cands[0])
    rng.shuffle(raw)
    out = []
    for r in raw:
        instr = (r.get("instruction") or "").strip()
        ctx = (r.get("context") or "").strip()
        resp = (r.get("response") or "").strip()
        if len(instr) < 10 or len(resp) < 10:
            continue
        if len(instr) + len(ctx) + len(resp) > 6000:
            continue
        user = instr if not ctx else f"{instr}\n\nContext:\n{ctx}"
        if WS.sub(" ", user.strip().lower()) in existing_user_texts:
            continue
        out.append(
            {
                "id": f"dolly-r5-{len(out):04d}",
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
        if len(out) >= n:
            break
    if len(out) < n:
        raise SystemExit(f"only found {len(out)} new Dolly items, wanted {n}")
    return out


def existing_dolly_texts(sft_rows: list[dict], extra_raw: list[dict]) -> set[str]:
    texts = set()
    for r in sft_rows:
        if r.get("label_source") != "dolly15k_general_sft" and r.get("task") != "general_sft":
            # still collect if source is dolly
            if "dolly" not in str(r.get("source") or "").lower() and "dolly" not in str(r.get("label_source") or "").lower():
                continue
        user = next((m["content"] for m in r.get("messages") or [] if m.get("role") == "user"), "")
        if user:
            texts.add(WS.sub(" ", user.strip().lower()))
    for r in extra_raw:
        t = r.get("text") or ""
        if t:
            texts.add(WS.sub(" ", t.strip().lower()))
    return texts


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
    if not r3:
        raise SystemExit(f"missing {R3_SFT}")
    if not r4_gold:
        raise SystemExit(f"missing {R4_GOLD}")
    if not r5_gold:
        raise SystemExit(f"missing {R5_GOLD}")
    r4_sft = [to_sft_extended(r) for r in r4_gold]
    r4_rep = repeat_sft(r4_sft, R4_GOLD_REPEAT)
    r5_sft = [to_sft_soc(r) for r in r5_gold]
    r5_rep = repeat_sft(r5_sft, R5_GOLD_REPEAT)

    existing = existing_dolly_texts(r3, load_jsonl(R4_DOLLY))
    extra_dolly = load_extra_dolly(existing, EXTRA_DOLLY_N, rng)
    dolly_sft = [sft_general(r) for r in extra_dolly]

    train = list(r3) + r4_rep + r5_rep + dolly_sft
    rng.shuffle(train)
    OUT.mkdir(parents=True, exist_ok=True)
    write_jsonl(OUT / "train.jsonl", train)
    write_jsonl(OUT / "r5_soc_gold.unique.sft.jsonl", r5_sft)
    write_jsonl(OUT / "r4_gold.unique.sft.jsonl", r4_sft)
    write_jsonl(OUT / "dolly_r5_extra.raw.jsonl", extra_dolly)
    r3_raw = load_jsonl(R3_RAW)
    write_jsonl(OUT / "train.raw.jsonl", r3_raw + r4_gold + r5_gold + extra_dolly)

    stats = {
        "seed": SEED,
        "r3_sft_replay": len(r3),
        "r4_gold_unique": len(r4_gold),
        "r4_gold_repeat": R4_GOLD_REPEAT,
        "r4_gold_sft": len(r4_rep),
        "r5_gold_unique": len(r5_gold),
        "r5_gold_repeat": R5_GOLD_REPEAT,
        "r5_gold_sft": len(r5_rep),
        "r5_gold_by_label": dict(Counter(r["label"] for r in r5_gold)),
        "r5_gold_by_task": dict(Counter(r.get("task") for r in r5_gold)),
        "r5_gold_by_channel": dict(Counter(r.get("channel") for r in r5_gold)),
        "r5_gold_by_language": dict(Counter(r.get("language") for r in r5_gold)),
        "extra_dolly_n": len(dolly_sft),
        "dolly_license": "CC-BY-SA-3.0",
        "train_sft_n": len(train),
        "train_sft_labels": dict(Counter(r.get("label") for r in train)),
        "warm_start": "R4 ckpt-144",
        "prompt_policy": (
            "Replayed R3 SFT rows keep their original baked system prompt. "
            "R4 gold uses SYSTEM_PROMPT_EXTENDED. "
            "New R5 SOC gold uses SYSTEM_PROMPT_SOC with optional task/triage fields. "
            "Official judge eval on public test/gold stays on the baked old prompt."
        ),
    }
    (OUT / "stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False))
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
