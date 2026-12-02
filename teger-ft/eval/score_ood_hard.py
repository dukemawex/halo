#!/usr/bin/env python3
"""Per-slice / per-language metrics and bootstrap CIs for the ood_hard split."""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))
from metrics import score_predictions  # noqa: E402
from taxonomy import TACTICS_EXTENSION  # noqa: E402

GOLD = ROOT / "data" / "ood_hard" / "ood_hard.raw.jsonl"
REPORTS = ROOT / "reports"
N_BOOT = 2000
SEED = 42
SLICES = ("modern", "african", "non_english", "agent_intrusion")

# Credit a core-taxonomy slug when the model was not trained on the 2026-12 extensions.
LEGACY_EQUIV = {
    "ssrf_metadata_probe": {
        "ssrf_metadata_probe",
        "autonomous_attack_agent",
        "prompt_injection_exfil",
        "link_manipulation",
    },
    "credential_harvest_recon": {
        "credential_harvest_recon",
        "credential_harvesting",
        "autonomous_attack_agent",
        "prompt_injection_exfil",
    },
    "sybil_account_rotation": {
        "sybil_account_rotation",
        "autonomous_attack_agent",
        "pretexting",
    },
}


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def brief(scored: dict) -> dict:
    b, fmt, tac = scored["binary"], scored["format"], scored["tactics"]
    return {
        "n": scored.get("n_gold"),
        "accuracy": b["accuracy"],
        "phish_precision": b["phish_precision"],
        "phish_recall": b["phish_recall"],
        "phish_f1": b["phish_f1"],
        "false_positive_rate_benign": b["false_positive_rate_benign"],
        "format_valid_rate": fmt.get("format_valid_rate"),
        "tactic_set_micro_f1": tac["tactic_set_micro"]["f1"],
    }


def map_tactics(tactics: list[str], *, as_gold: bool) -> list[str]:
    """Replace extension slugs with a stable canonical plus keep core slugs.

    For gold, keep the extension slug (canonical). For pred, if the slug is in
    an extension's equivalence class, also emit that extension slug so a core
    model can match. We then compute set F1 on the union.
    """
    out = set()
    for t in tactics or []:
        if t in {"none", "unknown"}:
            continue
        out.add(t)
        if not as_gold:
            for ext, eq in LEGACY_EQUIV.items():
                if t in eq:
                    out.add(ext)
    return sorted(out)


def score_legacy(golds: list[dict], preds: list[dict]) -> dict:
    g2, p2 = [], []
    for g, p in zip(golds, preds):
        gg = dict(g)
        pp = dict(p)
        gg["tactics"] = map_tactics(g.get("tactics") or [], as_gold=True)
        pp["tactics"] = map_tactics(p.get("tactics") or [], as_gold=False)
        if g.get("label") == "benign":
            gg["tactics"] = ["none"]
            pp["tactics"] = ["none"] if p.get("label") == "benign" else pp["tactics"]
        g2.append(gg)
        p2.append(pp)
    return brief(score_predictions(g2, p2))


def bootstrap(golds: list[dict], preds: list[dict], n_boot=N_BOOT, seed=SEED) -> dict:
    n = len(golds)
    if n == 0:
        return {"n": 0, "n_boot": n_boot, "seed": seed, "point": {}, "ci95": {}, "legacy_tactic": {}}
    rng = np.random.default_rng(seed)
    keys = [
        "phish_f1",
        "phish_precision",
        "phish_recall",
        "accuracy",
        "false_positive_rate_benign",
        "tactic_set_micro_f1",
        "format_valid_rate",
        "legacy_tactic_micro_f1",
    ]
    buckets = {k: [] for k in keys}
    for _ in range(n_boot):
        take = rng.integers(0, n, size=n)
        gs = [golds[i] for i in take]
        ps = [preds[i] for i in take]
        sc = brief(score_predictions(gs, ps))
        leg = score_legacy(gs, ps)
        sc["legacy_tactic_micro_f1"] = leg["tactic_set_micro_f1"]
        for k in keys:
            val = sc.get(k)
            buckets[k].append(0.0 if val is None else val)
    point = brief(score_predictions(golds, preds))
    leg_point = score_legacy(golds, preds)
    point["legacy_tactic_micro_f1"] = leg_point["tactic_set_micro_f1"]
    out = {"n": n, "n_boot": n_boot, "seed": seed, "point": point, "ci95": {}}
    for k in keys:
        arr = np.asarray(buckets[k], dtype=np.float64)
        lo, hi = np.quantile(arr, [0.025, 0.975])
        out["ci95"][k] = {"lo": float(lo), "hi": float(hi), "mean_boot": float(arr.mean())}
    return out


def align(golds: list[dict], preds: list[dict]) -> tuple[list[dict], list[dict]]:
    by_id = {p["id"]: p for p in preds}
    gs, ps = [], []
    missing = 0
    for g in golds:
        if g["id"] in by_id:
            gs.append(g)
            ps.append(by_id[g["id"]])
        else:
            missing += 1
    if missing:
        print(f"warning: {missing} gold ids missing from preds", flush=True)
    return gs, ps


def subset(golds, preds, pred) -> tuple[list[dict], list[dict]]:
    gs, ps = [], []
    for g, p in zip(golds, preds):
        if pred(g):
            gs.append(g)
            ps.append(p)
    return gs, ps


def evaluate_one(name: str, golds: list[dict], pred_path: Path) -> dict:
    preds = load_jsonl(pred_path)
    gs, ps = align(golds, preds)
    report = {
        "model": name,
        "pred_path": str(pred_path),
        "overall": bootstrap(gs, ps),
        "by_slice": {},
        "by_language": {},
        "agent_intrusion_detail": {},
    }
    for sl in SLICES:
        g2, p2 = subset(gs, ps, lambda g, s=sl: s in (g.get("slices") or []))
        report["by_slice"][sl] = bootstrap(g2, p2)
    langs = sorted({g.get("language") or "und" for g in gs})
    for lang in langs:
        g2, p2 = subset(gs, ps, lambda g, lg=lang: (g.get("language") or "und") == lg)
        if len(g2) < 5:
            # still report point estimates; CIs on tiny n are wide
            pass
        report["by_language"][lang] = bootstrap(g2, p2)
    # agent slice: phish vs benign counts and which new tactics were predicted
    g_ag, p_ag = subset(gs, ps, lambda g: "agent_intrusion" in (g.get("slices") or []))
    if g_ag:
        pred_tacs = Counter()
        gold_tacs = Counter()
        for g, p in zip(g_ag, p_ag):
            for t in g.get("tactics") or []:
                gold_tacs[t] += 1
            for t in p.get("tactics") or []:
                pred_tacs[t] += 1
        report["agent_intrusion_detail"] = {
            "n": len(g_ag),
            "n_phish": sum(g["label"] == "phish" for g in g_ag),
            "n_benign": sum(g["label"] == "benign" for g in g_ag),
            "gold_tactics": dict(gold_tacs),
            "pred_tactics": dict(pred_tacs),
            "extension_slugs_in_preds": {
                s: pred_tacs.get(s, 0) for s in TACTICS_EXTENSION
            },
        }
    return report


def main() -> int:
    if not GOLD.exists():
        raise SystemExit(f"missing {GOLD}")
    golds = load_jsonl(GOLD)
    # default pred locations: volume copies under reports/eval_ood_hard/ or explicit args
    default = {
        "lora_r3_ckpt258": REPORTS / "eval_ood_hard" / "r3" / "preds.jsonl",
        "lora_r1_ckpt306": REPORTS / "eval_ood_hard" / "r1" / "preds.jsonl",
        "zero_shot_qwen3_4b": REPORTS / "eval_ood_hard" / "zero_shot" / "preds.jsonl",
        "tfidf": REPORTS / "preds_tfidf_ood_hard.jsonl",
    }
    # allow CLI: python score_ood_hard.py name=path ...
    mapping = dict(default)
    for arg in sys.argv[1:]:
        if "=" in arg:
            k, v = arg.split("=", 1)
            mapping[k] = Path(v)
    out = {
        "gold": str(GOLD),
        "n_gold": len(golds),
        "n_phish": sum(r["label"] == "phish" for r in golds),
        "n_benign": sum(r["label"] == "benign" for r in golds),
        "by_slice": {s: sum(s in (r.get("slices") or []) for r in golds) for s in SLICES},
        "by_language": dict(Counter(r.get("language") or "und" for r in golds)),
        "models": {},
    }
    for name, path in mapping.items():
        if not path.exists():
            print(f"skip {name}: missing {path}", flush=True)
            continue
        print(f"scoring {name} from {path} ...", flush=True)
        out["models"][name] = evaluate_one(name, golds, path)
        ov = out["models"][name]["overall"]["point"]
        print(f"  overall F1={ov['phish_f1']:.3f} FPR={ov['false_positive_rate_benign']:.3f} tac={ov['tactic_set_micro_f1']:.3f}", flush=True)
    dest = REPORTS / "ood_hard_metrics.json"
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print("wrote", dest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
