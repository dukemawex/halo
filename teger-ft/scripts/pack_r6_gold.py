#!/usr/bin/env python3
"""Verify, defang, and near-dup-filter R6 gold against ALL test splits.

Drops cosine >= 0.9 matches vs official, gold_test_r2, ood_hard, soc_agentic,
general_standard, general_probe, vals, and the real-world held-out test if
present. Does not drop near-dups of prior TRAIN gold (those are intended
replays). Never uses the real-world test as training data.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "eval"))

from taxonomy import SOC_TASKS, SOC_DOORS, SOURCE_TYPES  # noqa: E402
from verify_and_pack_r5_soc import (  # noqa: E402
    CROWD,
    defang_text,
    dump_jsonl,
    has_live_url,
    load_jsonl,
    near_dup_filter,
    norm,
)

GEN = ROOT / "data" / "r6" / "gold" / "generated_raw.jsonl"
OUT_RAW = ROOT / "data" / "r6" / "gold" / "r6_gold.raw.jsonl"
OUT_DROP = ROOT / "data" / "r6" / "gold" / "r6_gold.dropped.jsonl"
STATS = ROOT / "data" / "r6" / "gold" / "pack_stats.json"
REALWORLD = ROOT / "data" / "r6" / "realworld" / "realworld_test.raw.jsonl"

TEST_REFS = {
    "official_test": ROOT / "data/processed/test.raw.jsonl",
    "gold_test_r2": ROOT / "data/processed_r2/gold_test_r2.raw.jsonl",
    "ood_hard": ROOT / "data/ood_hard/ood_hard.raw.jsonl",
    "soc_agentic": ROOT / "data/r5_soc/soc_agentic.raw.jsonl",
    "val_r1": ROOT / "data/processed/val.raw.jsonl",
    "val_r3": ROOT / "data/processed_r3/val.raw.jsonl",
    "general_standard": ROOT / "eval/general_standard.jsonl",
    "general_probe": ROOT / "eval/general_probe.jsonl",
    "realworld_test": REALWORLD,
}


def load_ref_texts() -> dict[str, list[str]]:
    out = {}
    for name, path in TEST_REFS.items():
        rows = load_jsonl(path) if path.exists() else []
        texts = []
        for r in rows:
            t = r.get("text")
            if not t and r.get("messages"):
                user = next((m["content"] for m in r["messages"] if m.get("role") == "user"), "")
                t = user
            if t:
                texts.append(norm(t))
        out[name] = texts
        print(f"  ref {name}: {len(texts)} from {path if path.exists() else 'MISSING'}", flush=True)
    return out


def light_review(row: dict) -> dict:
    rec = {**row, "text": defang_text(row.get("text") or "")}
    reasons = []
    if len(norm(rec["text"])) < 25:
        return {**rec, "rule_action": "drop", "rule_reasons": ["too_short"]}
    if rec.get("label") not in {"phish", "benign"}:
        return {**rec, "rule_action": "drop", "rule_reasons": ["bad_label"]}
    if rec.get("channel") not in SOURCE_TYPES:
        rec["channel"] = rec.get("channel") or "email"
        # keep non-standard official channels if already in SOURCE_TYPES after schema updates
        if rec["channel"] not in SOURCE_TYPES:
            rec["channel"] = "email"
            reasons.append("channel_coerced")
    if CROWD.search(rec["text"]) or CROWD.search(json.dumps(rec.get("triage") or {})):
        return {**rec, "rule_action": "drop", "rule_reasons": ["vendor_trademark"]}
    if has_live_url(rec["text"]):
        rec["text"] = defang_text(rec["text"])
        reasons.append("defanged_live_url")
    # Do not invent a SOC task on detection-only official/non-English gold.
    task = rec.get("task") or ""
    if task and task not in SOC_TASKS:
        rec["task"] = "detection_triage"
        reasons.append("task_coerced")
    tri = rec.get("triage") if isinstance(rec.get("triage"), dict) else {}
    if task:
        door = str(tri.get("door") or "two_way").lower()
        if door not in SOC_DOORS:
            door = "two_way"
            reasons.append("door_coerced")
        nha = True if door == "one_way" else bool(tri.get("needs_human_approval", False))
        tri["door"] = door
        tri["needs_human_approval"] = nha
        rec["triage"] = tri
    else:
        rec["task"] = ""
        rec["triage"] = {}
    rec["rule_action"] = "keep"
    rec["rule_reasons"] = reasons
    return rec


def main() -> int:
    rows = load_jsonl(GEN)
    if not rows:
        raise SystemExit(f"missing or empty {GEN}")
    kept, dropped = [], []
    for row in rows:
        rec = light_review(row)
        if rec["rule_action"] == "drop":
            rec["exclude_reason"] = ",".join(rec.get("rule_reasons") or ["rule_drop"])
            dropped.append(rec)
        else:
            kept.append(rec)
    refs = load_ref_texts()
    kept, nd_drop, nd_stats = near_dup_filter(kept, refs)
    packed = []
    for i, r in enumerate(kept, 1):
        rec = dict(r)
        rec["id"] = f"r6-gold-{i:04d}"
        rec["label_source"] = (rec.get("label_source") or "") + "+rule_pack"
        rec["split"] = "train"
        packed.append(rec)
    dump_jsonl(OUT_RAW, packed)
    dump_jsonl(OUT_DROP, dropped + nd_drop)
    stats = {
        "input": len(rows),
        "rule_dropped": len(dropped),
        "near_dup_dropped": len(nd_drop),
        "kept": len(packed),
        "near_dup": nd_stats,
        "label_counts": dict(Counter(r.get("label") for r in packed)),
        "language_counts": dict(Counter(r.get("language") for r in packed)),
        "task_counts": dict(Counter(r.get("task") or "none" for r in packed)),
        "door_counts": dict(Counter((r.get("triage") or {}).get("door") for r in packed if (r.get("triage") or {}).get("door"))),
    }
    STATS.write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
