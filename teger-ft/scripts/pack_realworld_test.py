#!/usr/bin/env python3
"""Pack the held-out real-world test: official Firecrawl quotes, then Nazario top-up.

Official quotes must be grounded in saved page markdown. Nazario items are
CC-BY-4.0 (attribution required), text-only, defanged, and dropped on
char-cosine >= 0.9 vs ALL test splits and ALL train (R3 including
ealvaradob, R4 gold, R5 gold, R6 mix). Never used for training.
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
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "eval"))

from verify_and_pack_r5_soc import (  # noqa: E402
    defang_text,
    dump_jsonl,
    has_live_url,
    load_jsonl,
    near_dup_filter,
    norm,
)

PAGES = ROOT / "data" / "r6" / "realworld" / "pages"
RAW = ROOT / "data" / "r6" / "realworld" / "extracted_raw.jsonl"
NAZARIO = ROOT / "data" / "r6" / "nazario" / "nazario_candidates.jsonl"
OUT = ROOT / "data" / "r6" / "realworld" / "realworld_test.raw.jsonl"
EVAL_COPY = ROOT / "eval" / "realworld_test.raw.jsonl"
DROP = ROOT / "data" / "r6" / "realworld" / "realworld_test.dropped.jsonl"
STATS = ROOT / "data" / "r6" / "realworld" / "pack_stats.json"
SEED = 42
TARGET = 180
# Prefer newer Nazario years when sampling after dedupe
YEAR_QUOTAS = {"2025": 50, "2024": 45, "2023": 40, "2022": 25, "2021": 14}

REFS = {
    "official_test": ROOT / "data/processed/test.raw.jsonl",
    "gold_test_r2": ROOT / "data/processed_r2/gold_test_r2.raw.jsonl",
    "ood_hard": ROOT / "data/ood_hard/ood_hard.raw.jsonl",
    "soc_agentic": ROOT / "data/r5_soc/soc_agentic.raw.jsonl",
    "val_r1": ROOT / "data/processed/val.raw.jsonl",
    "val_r3": ROOT / "data/processed_r3/val.raw.jsonl",
    "general_standard": ROOT / "eval/general_standard.jsonl",
    "general_probe": ROOT / "eval/general_probe.jsonl",
    "train_r3": ROOT / "data/processed_r3/train.raw.jsonl",
    "r4_gold": ROOT / "data/r4_gold/r4_gold.raw.jsonl",
    "r5_soc_gold": ROOT / "data/r5_soc/r5_soc_gold.raw.jsonl",
    "r6_gold": ROOT / "data/r6/gold/r6_gold.raw.jsonl",
    "train_r6": ROOT / "data/processed_r6/train.raw.jsonl",
}

BANNED_SOURCES = ("advisory-illustration", "invented", "openai-synthetic", "openrouter-synthetic")


def page_blob() -> str:
    parts = []
    if PAGES.exists():
        for f in PAGES.glob("*.md"):
            parts.append(f.read_text())
    return "\n".join(parts)


def normalize_quotes(s: str) -> str:
    s = (s or "").replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", s).strip()


def is_grounded(text: str, blob: str) -> bool:
    nt = normalize_quotes(text)
    if len(nt) < 25:
        return False
    nb = normalize_quotes(blob)
    if nt in nb:
        return True
    if len(nt) > 60 and nt[:60] in nb:
        return True
    return False


def load_refs() -> dict[str, list[str]]:
    out = {}
    for name, path in REFS.items():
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


def clean_official(rows: list[dict], blob: str) -> tuple[list[dict], list[dict]]:
    kept, dropped = [], []
    for r in rows:
        rec = dict(r)
        src = str(rec.get("source") or "")
        if any(b in src.lower() for b in BANNED_SOURCES):
            rec["exclude_reason"] = "invented_or_synthetic_source"
            dropped.append(rec)
            continue
        text = rec.get("text") or ""
        if not is_grounded(text, blob):
            rec["exclude_reason"] = "ungrounded_not_in_page_markdown"
            dropped.append(rec)
            continue
        rec["text"] = defang_text(text)
        if has_live_url(rec["text"]):
            rec["exclude_reason"] = "live_url_after_defang"
            dropped.append(rec)
            continue
        rec["split"] = "test"
        rec["held_out"] = True
        rec["used_for_train"] = False
        rec["family"] = "official_advisory_quote"
        kept.append(rec)
    return kept, dropped


def sample_nazario(pool: list[dict], need: int, rng: random.Random) -> list[dict]:
    by_year: dict[str, list[dict]] = {}
    for r in pool:
        by_year.setdefault(str(r.get("year_era") or "unk"), []).append(r)
    for y in by_year:
        rng.shuffle(by_year[y])
    picked = []
    # first pass: quotas scaled to `need`
    scale = need / max(1, sum(YEAR_QUOTAS.values()))
    for year, quota in YEAR_QUOTAS.items():
        take = min(len(by_year.get(year, [])), max(0, int(round(quota * scale))))
        chosen = by_year.get(year, [])[:take]
        picked.extend(chosen)
        by_year[year] = by_year.get(year, [])[take:]
    # fill remainder from leftover, newest first
    if len(picked) < need:
        rest = []
        for year in ("2025", "2024", "2023", "2022", "2021", "unk"):
            rest.extend(by_year.get(year, []))
        picked.extend(rest[: need - len(picked)])
    return picked[:need]


def assign_ids(rows: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(rows, 1):
        rec = dict(r)
        rec["id"] = f"realworld-r6-{i:04d}"
        rec["split"] = "test"
        rec["held_out"] = True
        rec["used_for_train"] = False
        out.append(rec)
    return out


def main() -> int:
    rng = random.Random(SEED)
    blob = page_blob()
    official_raw = load_jsonl(RAW)
    official, off_drop = clean_official(official_raw, blob)
    nazario_raw = load_jsonl(NAZARIO)
    refs = load_refs()

    official, off_nd, off_nd_stats = near_dup_filter(official, refs)
    # Nazario also vs official quotes already kept
    refs_plus = dict(refs)
    refs_plus["official_quotes_kept"] = [norm(r["text"]) for r in official]
    nazario, naz_nd, naz_nd_stats = near_dup_filter(nazario_raw, refs_plus)

    need = max(0, TARGET - len(official))
    nazario_sample = sample_nazario(nazario, need, rng)
    packed = assign_ids(official + nazario_sample)
    dump_jsonl(OUT, packed)
    EVAL_COPY.parent.mkdir(parents=True, exist_ok=True)
    dump_jsonl(EVAL_COPY, packed)
    dump_jsonl(DROP, off_drop + off_nd + naz_nd)
    composition = {
        "official_advisory_quotes": len(official),
        "nazario_cc_by_4_0": len(nazario_sample),
        "total": len(packed),
        "official_publishers": dict(Counter(r.get("publisher") for r in official)),
        "nazario_years": dict(Counter(r.get("year_era") for r in nazario_sample)),
        "label_counts": dict(Counter(r.get("label") for r in packed)),
        "channel_counts": dict(Counter(r.get("channel") for r in packed)),
    }
    stats = {
        "seed": SEED,
        "target": TARGET,
        "official_input": len(official_raw),
        "official_kept": len(official),
        "official_dropped": len(off_drop) + len(off_nd),
        "official_near_dup": off_nd_stats,
        "nazario_input": len(nazario_raw),
        "nazario_after_near_dup": len(nazario),
        "nazario_near_dup_dropped": len(naz_nd),
        "nazario_near_dup": naz_nd_stats,
        "nazario_sampled": len(nazario_sample),
        "composition": composition,
        "note": (
            "Held-out only; never used for training. Official items are verbatim "
            "quotes from public regulator/CERT/consumer-protection pages collected "
            "with Firecrawl, with source URL and license note. Nazario top-up is "
            "CC-BY-4.0 (Nazario, J., Phishing corpus, https://monkey.org/~jose/phishing/), "
            "years 2021-2025 public mboxes, text-only and defanged. Items with "
            "char-cosine >= 0.9 vs any train (incl. ealvaradob/R3 and the R6 mix) "
            "or test split were dropped. This split is phishing-heavy; FPR is only "
            "meaningful if benign items are present."
        ),
    }
    STATS.write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
