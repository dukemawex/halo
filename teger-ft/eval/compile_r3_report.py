#!/usr/bin/env python3
"""Compile r3 vs r1/r2/zero-shot/TF-IDF, plus a cheap LoRA-or-zero-shot ensemble."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))
from metrics import score_predictions  # noqa: E402

REPORTS = ROOT / "reports"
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
AGENT = [
    "autonomous_attack_agent",
    "malicious_agent_artifact",
    "agent_honeypot_deception",
    "prompt_injection_exfil",
    "agent_social_engineering",
]


def loadj(path: Path):
    return json.loads(path.read_text())


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def find(*cands: str) -> Path:
    paths = [Path(c) if c.startswith("/") else REPORTS / c for c in cands]
    for p in paths:
        if p.exists():
            return p
    # rglob fallback on basename
    name = Path(cands[0]).name
    hits = list(REPORTS.rglob(name)) + list((ROOT / "data").rglob(name))
    if hits:
        return hits[0]
    raise FileNotFoundError(" / ".join(cands))


def brief(scored: dict) -> dict:
    b, fmt, tac = scored["binary"], scored["format"], scored["tactics"]
    return {
        "n": scored.get("n_gold"),
        "accuracy": round(b["accuracy"], 4),
        "phish_precision": round(b["phish_precision"], 4),
        "phish_recall": round(b["phish_recall"], 4),
        "phish_f1": round(b["phish_f1"], 4),
        "false_positive_rate_benign": round(b["false_positive_rate_benign"], 4),
        "format_valid_rate": round(fmt["format_valid_rate"], 4),
        "tactic_set_micro_f1": round(tac["tactic_set_micro"]["f1"], 4),
    }


def tactic_recall(scored: dict, slugs: list[str]) -> dict:
    pt = scored["tactics"].get("per_tactic") or {}
    out = {}
    for s in slugs:
        row = pt.get(s) or {}
        if not row:
            out[s] = None
            continue
        supp = int(row.get("support") or 0)
        rec = row.get("recall")
        tp = row.get("tp")
        out[s] = {
            "support": supp,
            "recall": None if rec is None else round(rec, 4),
            "tp": tp,
            "hit": f"{tp}/{supp}" if supp else "0/0",
        }
    return out


def or_ensemble(a: list[dict], b: list[dict], tag: str) -> list[dict]:
    by_b = {r["id"]: r for r in b}
    out = []
    for ra in a:
        rb = by_b.get(ra["id"])
        if rb is None:
            pred = dict(ra)
            pred["model"] = tag
            out.append(pred)
            continue
        la = (ra.get("label") or "").lower()
        lb = (rb.get("label") or "").lower()
        if la == "phish" or lb == "phish":
            src = ra if la == "phish" else rb
            pred = dict(src)
            pred["label"] = "phish"
            if not pred.get("tactics"):
                pred["tactics"] = src.get("tactics") or ["unknown"]
        else:
            pred = dict(ra)
        pred["model"] = tag
        pred["format_valid"] = bool(ra.get("format_valid")) or bool(rb.get("format_valid"))
        out.append(pred)
    return out


def gold_slice_teger(golds: list[dict], scored_preds: list[dict]) -> dict | None:
    ids = {g["id"] for g in golds if str(g.get("id") or "").startswith("teger-gold-")}
    if not ids:
        return None
    g = [r for r in golds if r["id"] in ids]
    p = [r for r in scored_preds if r["id"] in ids]
    if not p:
        return None
    return brief(score_predictions(g, p))


def main() -> int:
    orig_gold = load_jsonl(ROOT / "data/processed/test.raw.jsonl")
    gold_gold = load_jsonl(ROOT / "data/processed_r2/gold_test_r2.raw.jsonl")

    paths = {
        "r1_orig": find("eval_raw/eval/metrics_lora_ckpt306.json", "metrics_lora_ckpt306.json"),
        "zs_orig": find("eval_raw/eval/metrics_zero_shot.json", "metrics_zero_shot.json"),
        "r2_orig_400": find("eval_r2_raw/eval_r2/metrics_r2_original_test.json", "metrics_r2_original_test.json"),
        "r2_orig_768": find("eval_r3_raw/eval_r3/metrics_r2_original_test_tok768.json", "metrics_r2_original_test_tok768.json"),
        "r3_orig": find("eval_r3_raw/eval_r3/metrics_r3_original_test.json", "metrics_r3_original_test.json"),
        "r1_gold": find("eval_r2_raw/eval_r2/metrics_ckpt306_gold_test_r2.json", "metrics_ckpt306_gold_test_r2.json"),
        "zs_gold": find("eval_r2_raw/eval_r2/metrics_zero_shot_gold_test_r2.json", "metrics_zero_shot_gold_test_r2.json"),
        "r2_gold": find("eval_r2_raw/eval_r2/metrics_r2_gold_test_r2.json", "metrics_r2_gold_test_r2.json"),
        "r3_gold": find("eval_r3_raw/eval_r3/metrics_r3_gold_test_r2.json", "metrics_r3_gold_test_r2.json"),
        "tfidf_orig": find("metrics_tfidf_r3_original_test.json"),
        "tfidf_gold": find("metrics_tfidf_r3_gold_test_r2.json"),
        "r1_gen": find("metrics_ckpt306_general.json", "eval_r2_raw/eval_r2/metrics_ckpt306_general.json"),
        "zs_gen": find("metrics_zero_shot_general.json", "eval_r2_raw/eval_r2/metrics_zero_shot_general.json"),
        "r2_gen": find("metrics_r2_general.json", "eval_r2_raw/eval_r2/metrics_r2_general.json"),
        "r3_gen": find("eval_r3_raw/eval_r3/metrics_r3_general.json", "metrics_r3_general.json"),
        "r1_orig_preds": find("eval_raw/eval/metrics_lora_ckpt306.jsonl"),
        "zs_orig_preds": find("eval_raw/eval/metrics_zero_shot.jsonl"),
        "r3_orig_preds": find("eval_r3_raw/eval_r3/metrics_r3_original_test.jsonl"),
        "r2_orig_768_preds": find("eval_r3_raw/eval_r3/metrics_r2_original_test_tok768.jsonl"),
        "r1_gold_preds": find("eval_r2_raw/eval_r2/metrics_ckpt306_gold_test_r2.jsonl"),
        "zs_gold_preds": find("eval_r2_raw/eval_r2/metrics_zero_shot_gold_test_r2.jsonl"),
        "r2_gold_preds": find("eval_r2_raw/eval_r2/metrics_r2_gold_test_r2.jsonl"),
        "r3_gold_preds": find("eval_r3_raw/eval_r3/metrics_r3_gold_test_r2.jsonl"),
    }

    r1o, zso, r2o400, r2o768, r3o = [loadj(paths[k]) for k in ("r1_orig", "zs_orig", "r2_orig_400", "r2_orig_768", "r3_orig")]
    r1g, zsg, r2g, r3g = [loadj(paths[k]) for k in ("r1_gold", "zs_gold", "r2_gold", "r3_gold")]
    tfo, tfg = loadj(paths["tfidf_orig"]), loadj(paths["tfidf_gold"])

    # ensembles
    ens = {}
    r3_orig_preds = load_jsonl(paths["r3_orig_preds"])
    zs_orig_preds = load_jsonl(paths["zs_orig_preds"])
    r1_orig_preds = load_jsonl(paths["r1_orig_preds"])
    r3_gold_preds = load_jsonl(paths["r3_gold_preds"])
    zs_gold_preds = load_jsonl(paths["zs_gold_preds"])
    r1_gold_preds = load_jsonl(paths["r1_gold_preds"])

    ens_r3_zs_o = or_ensemble(r3_orig_preds, zs_orig_preds, "r3_or_zero_shot")
    ens_r3_r1_o = or_ensemble(r3_orig_preds, r1_orig_preds, "r3_or_r1")
    ens_r3_zs_g = or_ensemble(r3_gold_preds, zs_gold_preds, "r3_or_zero_shot")
    ens_r3_r1_g = or_ensemble(r3_gold_preds, r1_gold_preds, "r3_or_r1")
    ens["original_r3_or_zero_shot"] = score_predictions(orig_gold, ens_r3_zs_o)
    ens["original_r3_or_r1"] = score_predictions(orig_gold, ens_r3_r1_o)
    ens["gold_r3_or_zero_shot"] = score_predictions(gold_gold, ens_r3_zs_g)
    ens["gold_r3_or_r1"] = score_predictions(gold_gold, ens_r3_r1_g)
    for name, scored in ens.items():
        (REPORTS / f"metrics_{name}.json").write_text(json.dumps(scored, indent=2))

    def gen_brief(p: Path) -> dict:
        d = loadj(p)
        return {k: d[k] for k in ("n", "n_correct", "accuracy", "by_category") if k in d}

    report = {
        "original_test_n": 3243,
        "gold_test_r2_n": 132,
        "original_test": {
            "lora_r1_ckpt306": brief(r1o),
            "lora_r2_tok400": brief(r2o400),
            "lora_r2_tok768": brief(r2o768),
            "lora_r3_ckpt258": brief(r3o),
            "zero_shot_qwen3_4b": brief(zso),
            "tfidf_r3": brief(tfo),
            "ensemble_r3_or_zero_shot": brief(ens["original_r3_or_zero_shot"]),
            "ensemble_r3_or_r1": brief(ens["original_r3_or_r1"]),
        },
        "gold_test_r2": {
            "lora_r1_ckpt306": brief(r1g),
            "lora_r2": brief(r2g),
            "lora_r3_ckpt258": brief(r3g),
            "zero_shot_qwen3_4b": brief(zsg),
            "tfidf_r3": brief(tfg),
            "ensemble_r3_or_zero_shot": brief(ens["gold_r3_or_zero_shot"]),
            "ensemble_r3_or_r1": brief(ens["gold_r3_or_r1"]),
        },
        "focus_tactic_recall_gold_test_r2": {
            "lora_r1_ckpt306": tactic_recall(r1g, FOCUS),
            "lora_r2": tactic_recall(r2g, FOCUS),
            "lora_r3_ckpt258": tactic_recall(r3g, FOCUS),
            "zero_shot_qwen3_4b": tactic_recall(zsg, FOCUS),
        },
        "agent_threat_recall_original": {
            "lora_r1_ckpt306": tactic_recall(r1o, AGENT) | {"summary": r1o["tactics"].get("agent_threat_recall")},
            "lora_r2_tok768": tactic_recall(r2o768, AGENT) | {"summary": r2o768["tactics"].get("agent_threat_recall")},
            "lora_r3_ckpt258": tactic_recall(r3o, AGENT) | {"summary": r3o["tactics"].get("agent_threat_recall")},
            "zero_shot_qwen3_4b": tactic_recall(zso, AGENT) | {"summary": zso["tactics"].get("agent_threat_recall")},
        },
        "teger_gold_slice_original": {
            "lora_r1_ckpt306": gold_slice_teger(orig_gold, r1_orig_preds),
            "lora_r3_ckpt258": gold_slice_teger(orig_gold, r3_orig_preds),
            "zero_shot_qwen3_4b": gold_slice_teger(orig_gold, zs_orig_preds),
        },
        "general_probe": {
            "lora_r1_ckpt306": gen_brief(paths["r1_gen"]),
            "lora_r2": gen_brief(paths["r2_gen"]),
            "lora_r3_ckpt258": gen_brief(paths["r3_gen"]),
            "zero_shot_qwen3_4b": gen_brief(paths["zs_gen"]),
        },
    }

    # recommendation
    r1_orig_f1 = report["original_test"]["lora_r1_ckpt306"]["phish_f1"]
    r3_orig_f1 = report["original_test"]["lora_r3_ckpt258"]["phish_f1"]
    r1_gold_f1 = report["gold_test_r2"]["lora_r1_ckpt306"]["phish_f1"]
    r3_gold_f1 = report["gold_test_r2"]["lora_r3_ckpt258"]["phish_f1"]
    zs_gold_f1 = report["gold_test_r2"]["zero_shot_qwen3_4b"]["phish_f1"]
    # Duke's goal: beat r1 on gold without losing original-test F1
    beat_gold = r3_gold_f1 > r1_gold_f1
    hold_orig = r3_orig_f1 >= r1_orig_f1 - 0.005  # tiny tolerance
    if beat_gold and hold_orig:
        rec = "Submit r3 checkpoint-258."
        why = f"Beats r1 on gold F1 ({r3_gold_f1} vs {r1_gold_f1}) and holds original-test F1 ({r3_orig_f1} vs {r1_orig_f1})."
        pick = "r3_ckpt258"
    elif r3_gold_f1 > r1_gold_f1 and r3_orig_f1 < r1_orig_f1 - 0.005:
        rec = "Submit r1 checkpoint-306, unless organizers weight gold/OOD more than the 3,243 original test."
        why = (
            f"r3 beats r1 on gold F1 ({r3_gold_f1} vs {r1_gold_f1}) but loses original-test F1 "
            f"({r3_orig_f1} vs {r1_orig_f1}), missing Duke's hold-F1 goal."
        )
        pick = "r1_ckpt306"
    else:
        rec = "Submit r1 checkpoint-306."
        why = f"r3 did not beat r1 on gold ({r3_gold_f1} vs {r1_gold_f1}) and/or lost original-test F1 ({r3_orig_f1} vs {r1_orig_f1})."
        pick = "r1_ckpt306"
    # mention ensemble only if clearly better on both, as a possible inference-time add-on, not a trained checkpoint
    ens_note = (
        f"Cheap ensemble (flag if r3 or zero-shot flags) original F1 "
        f"{report['original_test']['ensemble_r3_or_zero_shot']['phish_f1']}, gold F1 "
        f"{report['gold_test_r2']['ensemble_r3_or_zero_shot']['phish_f1']}."
    )
    report["recommendation"] = {
        "pick": pick,
        "submit": rec,
        "why": why,
        "ensemble_note": ens_note,
        "paths": {
            "r3": "/mnt/halo/checkpoints/teger-qwen3-4b-lora-r3/checkpoint-258",
            "r1": "/mnt/halo/checkpoints/teger-qwen3-4b-lora-full/checkpoint-306",
            "r2": "/mnt/halo/checkpoints/teger-qwen3-4b-lora-r2/checkpoint-53",
        },
        "goal": "beat r1 on gold without losing original-test F1",
        "beat_r1_on_gold": beat_gold,
        "held_original_f1": hold_orig,
        "zero_shot_gold_f1": zs_gold_f1,
    }
    out = REPORTS / "heldout_eval_r3.json"
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
