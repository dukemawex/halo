#!/usr/bin/env python3
"""Rule verify + near-dup pack for R5 SOC gold and the held-out soc_agentic test.

Dedupe vs all test splits, ood_hard, R3/R4 gold, and the other R5 split
(char 3-5gram TF-IDF cosine >= 0.9). Never prints secrets.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from taxonomy import NONE_TACTIC, SOC_TASKS, SOC_DOORS, SOC_SEVERITY, TACTICS_ALL, SOURCE_TYPES  # noqa: E402

CHAR_DROP = 0.9
WS = re.compile(r"\s+")
FAKE_HOST = re.compile(r"(?i)(\.example|\.invalid|example\.(ng|ke|za|gh|com)|corp\.example|rfc5737|example\.invalid)")
LIVE_URL = re.compile(r"https?://[^\s)\]>\"']+", re.I)
CROWD = re.compile(r"(?i)\b(crowdstrike|falcon (sensor|complete|prevent|insight)|charlotte ai|agentworks)\b")
ALLOWED_TACTICS = set(TACTICS_ALL) | {NONE_TACTIC, "unknown"}


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def dump_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def norm(text: str) -> str:
    return WS.sub(" ", (text or "").strip().lower())


def defang_text(text: str) -> str:
    def _sub(m: re.Match) -> str:
        url = m.group(0)
        if FAKE_HOST.search(url):
            return url
        return re.sub(r"(?i)https?://([^/\s]+)", r"https://\1.invalid.example", url, count=1)

    return LIVE_URL.sub(_sub, text or "")


def has_live_url(text: str) -> bool:
    return any(not FAKE_HOST.search(m.group(0)) for m in LIVE_URL.finditer(text or ""))


def rule_review(row: dict) -> dict:
    rec = {**row, "text": defang_text(row.get("text") or "")}
    text = rec["text"]
    reasons: list[str] = []
    action = "keep"
    if len(norm(text)) < 40:
        return {**rec, "rule_action": "drop", "rule_reasons": ["too_short"]}
    if rec.get("label") not in {"phish", "benign"}:
        return {**rec, "rule_action": "drop", "rule_reasons": ["bad_label"]}
    if rec.get("channel") not in SOURCE_TYPES:
        reasons.append("bad_channel_coerced")
        rec["channel"] = "alert"
    if rec.get("task") not in SOC_TASKS:
        rec["task"] = rec.get("task") or "detection_triage"
        reasons.append("task_coerced")
    if CROWD.search(text) or CROWD.search(json.dumps(rec.get("triage") or {})):
        action = "drop"
        reasons.append("vendor_trademark")
    tri = rec.get("triage") if isinstance(rec.get("triage"), dict) else {}
    door = str(tri.get("door") or "two_way").lower()
    if door not in SOC_DOORS:
        door = "two_way"
        reasons.append("door_coerced")
    nha = tri.get("needs_human_approval")
    if door == "one_way":
        nha = True
    elif not isinstance(nha, bool):
        nha = False
    sev = str(tri.get("severity") or "low").lower()
    if sev not in SOC_SEVERITY:
        sev = "high" if rec["label"] == "phish" else "low"
        reasons.append("severity_coerced")
    ev = tri.get("evidence") or []
    if isinstance(ev, str):
        ev = [ev]
    ev = [WS.sub(" ", str(e)).strip() for e in ev if str(e).strip()][:6]
    if not ev:
        ev = [text[:160]]
        reasons.append("evidence_fallback")
    tri = {
        "verdict": WS.sub(" ", str(tri.get("verdict") or ("true_positive" if rec["label"] == "phish" else "approved"))).strip(),
        "severity": sev,
        "evidence": ev,
        "recommended_next_step": WS.sub(" ", str(tri.get("recommended_next_step") or "Human review.")).strip()[:400],
        "door": door,
        "needs_human_approval": nha,
    }
    rec["triage"] = tri
    tacts = rec.get("tactics") or []
    if isinstance(tacts, str):
        tacts = [tacts]
    tacts = [t for t in tacts if t in ALLOWED_TACTICS]
    if rec["label"] == "benign":
        tacts = [NONE_TACTIC]
    elif not tacts or tacts == [NONE_TACTIC]:
        tacts = [{
            "detection_triage": "pretexting",
            "security_health": "coverage_gap",
            "patch_planning": "unpatched_exposure",
            "asset_owner_discovery": "unmanaged_asset",
            "shadow_remote_access": "unsanctioned_remote_access",
            "ai_usage": "unsanctioned_ai_usage",
        }.get(rec.get("task"), "pretexting")]
        reasons.append("tactics_defaulted")
    rec["tactics"] = tacts
    if has_live_url(row.get("text") or ""):
        reasons.append("defanged_live_url")
    rec["rule_action"] = action
    rec["rule_reasons"] = reasons
    return rec


def apply_rules(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    kept, dropped = [], []
    for row in rows:
        rec = rule_review(row)
        if rec["rule_action"] == "drop":
            rec["exclude_reason"] = ",".join(rec.get("rule_reasons") or ["rule_drop"])
            rec["verify_status"] = "rule_drop"
            dropped.append(rec)
        else:
            rec["verify_status"] = "rule_" + rec["rule_action"]
            kept.append(rec)
    return kept, dropped


def load_split_texts(extra: dict[str, Path] | None = None) -> dict[str, list[str]]:
    specs = {
        "ood_hard": ROOT / "data/ood_hard/ood_hard.raw.jsonl",
        "original_test": ROOT / "data/processed/test.raw.jsonl",
        "gold_test_r2": ROOT / "data/processed_r2/gold_test_r2.raw.jsonl",
        "val_r1": ROOT / "data/processed/val.raw.jsonl",
        "val_r3": ROOT / "data/processed_r3/val.raw.jsonl",
        "train_r3": ROOT / "data/processed_r3/train.raw.jsonl",
        "r4_gold": ROOT / "data/r4_gold/r4_gold.raw.jsonl",
    }
    if extra:
        specs.update(extra)
    out = {}
    for name, path in specs.items():
        rows = load_jsonl(path) if path.exists() else []
        texts = []
        for r in rows:
            t = r.get("text")
            if not t and r.get("messages"):
                user = next((m["content"] for m in r["messages"] if m.get("role") == "user"), "")
                t = re.sub(r"^Channel:\s*\w+\s*", "", user).strip()
            if t:
                texts.append(norm(t))
        out[name] = texts
        print(f"  ref {name}: {len(texts)} from {path if path.exists() else 'MISSING'}", flush=True)
    return out


def max_cosine(test_texts, train_texts, step=256) -> np.ndarray:
    if not test_texts or not train_texts:
        return np.zeros(len(test_texts))
    vec = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1, max_features=80_000)
    mat = vec.fit_transform(list(train_texts) + list(test_texts))
    x_tr, x_te = mat[: len(train_texts)], mat[len(train_texts) :]
    out = np.zeros(len(test_texts), dtype=np.float64)
    for start in range(0, len(test_texts), step):
        sl = slice(start, min(start + step, len(test_texts)))
        out[sl] = cosine_similarity(x_te[sl], x_tr).max(axis=1)
    return out


def near_dup_filter(rows: list[dict], refs: dict[str, list[str]]) -> tuple[list[dict], list[dict], dict]:
    te = [norm(r["text"]) for r in rows]
    per_ref = {}
    max_by_item = np.zeros(len(rows))
    max_ref = [""] * len(rows)
    for name, texts in refs.items():
        print(f"near-dup vs {name} n={len(texts)} ...", flush=True)
        sims = max_cosine(te, texts) if texts else np.zeros(len(rows))
        hits = int((sims >= CHAR_DROP).sum())
        per_ref[name] = {"n_ref": len(texts), "n_dropped": hits, "max_cosine": float(sims.max()) if len(sims) else 0.0}
        for i, s in enumerate(sims):
            if s >= max_by_item[i]:
                max_by_item[i] = s
                max_ref[i] = name
    kept, dropped, seen = [], [], set()
    internal = 0
    for r, s, name, key in zip(rows, max_by_item, max_ref, te):
        rec = {**r, "max_char_cosine_vs_refs": float(s), "max_char_cosine_ref": name}
        if key in seen:
            rec["exclude_reason"] = "internal_duplicate"
            rec["verify_status"] = "near_dup"
            dropped.append(rec)
            internal += 1
            continue
        if s >= CHAR_DROP:
            rec["exclude_reason"] = f"char_cosine_{s:.3f}_vs_{name}_ge_{CHAR_DROP}"
            rec["verify_status"] = "near_dup"
            dropped.append(rec)
            continue
        seen.add(key)
        kept.append(rec)
    stats = {"char_cosine_threshold": CHAR_DROP, "per_ref": per_ref, "internal_duplicates": internal, "kept": len(kept), "dropped": len(dropped)}
    return kept, dropped, stats


def assign_ids(rows: list[dict], prefix: str) -> list[dict]:
    out = []
    for i, r in enumerate(rows, 1):
        rec = dict(r)
        rec["id"] = f"{prefix}-{i:04d}"
        rec["label_source"] = rec.get("label_source", "") + "+rule_pack"
        rec["split"] = "train" if prefix.startswith("r5-soc") else "test"
        out.append(rec)
    return out


def pack(name: str, src: Path, dest: Path, prefix: str, extra_refs: dict[str, Path] | None = None) -> dict:
    raw = load_jsonl(src)
    kept, rule_drop = apply_rules(raw)
    refs = load_split_texts(extra_refs)
    kept, near_drop, stats = near_dup_filter(kept, refs)
    packed = assign_ids(kept, prefix)
    dump_jsonl(dest, packed)
    dropped = rule_drop + near_drop
    dump_jsonl(dest.with_suffix(".dropped.jsonl"), dropped)
    summary = {
        "name": name,
        "src": str(src),
        "dest": str(dest),
        "raw": len(raw),
        "rule_dropped": len(rule_drop),
        "near_dup_dropped": len(near_drop),
        "packed": len(packed),
        "labels": dict(Counter(r["label"] for r in packed)),
        "tasks": dict(Counter(r.get("task") for r in packed)),
        "channels": dict(Counter(r.get("channel") for r in packed)),
        "languages": dict(Counter(r.get("language") for r in packed)),
        "doors": dict(Counter((r.get("triage") or {}).get("door") for r in packed)),
        "near_dup": stats,
    }
    dest.with_suffix(".stats.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if not args.train and not args.test:
        args.train = args.test = True
    out = {}
    train_path = ROOT / "data/r5_soc/r5_soc_gold.raw.jsonl"
    test_path = ROOT / "data/r5_soc/soc_agentic.raw.jsonl"
    if args.train:
        out["train"] = pack(
            "r5_soc_gold",
            ROOT / "data/r5_soc/generated_raw.jsonl",
            train_path,
            "r5-soc",
        )
    if args.test:
        extra = {}
        if train_path.exists():
            extra["r5_soc_gold"] = train_path
        out["test"] = pack(
            "soc_agentic",
            ROOT / "data/r5_soc/test_generated_raw.jsonl",
            test_path,
            "soc-agentic",
            extra_refs=extra,
        )
    (ROOT / "reports/r5_soc_pack_stats.json").write_text(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
