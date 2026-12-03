"""Score optional SOC fields on soc_agentic preds (label metrics stay in run_judge_eval)."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


def _load(path: Path):
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def _norm(s) -> str:
    return " ".join(str(s or "").strip().lower().split())



VERDICT_ENUM = {
    "malicious",
    "false_positive",
    "insufficient_evidence",
    "sanctioned",
    "needs_review",
}

# Map common free-form gold/pred strings onto the closed enum for reporting.
_VERDICT_MAP = {
    "malicious": "malicious",
    "true_positive": "malicious",
    "true positive": "malicious",
    "actionable": "malicious",
    "threat": "malicious",
    "phishing": "malicious",
    "phish": "malicious",
    "unsanctioned": "malicious",
    "false_positive": "false_positive",
    "false positive": "false_positive",
    "documented_false_positive": "false_positive",
    "documented false positive": "false_positive",
    "fp": "false_positive",
    "insufficient_evidence": "insufficient_evidence",
    "insufficient evidence": "insufficient_evidence",
    "needs_review": "needs_review",
    "needs review": "needs_review",
    "sanctioned": "sanctioned",
    "approved": "sanctioned",
    "healthy": "sanctioned",
    "already_patched": "sanctioned",
    "already patched": "sanctioned",
    "authorized": "sanctioned",
    "excepted": "sanctioned",
}


def map_verdict(s) -> str:
    n = _norm(s)
    if n in VERDICT_ENUM:
        return n
    if n in _VERDICT_MAP:
        return _VERDICT_MAP[n]
    for key, val in _VERDICT_MAP.items():
        if key and key in n:
            return val
    return ""

def score(golds: list[dict], preds: list[dict]) -> dict:
    by = {str(p["id"]): p for p in preds}
    n = 0
    task_ok = door_ok = nha_ok = verdict_ok = verdict_enum_ok = pred_enum = 0
    has_triage = 0
    missing = 0
    doors = Counter()
    for g in golds:
        p = by.get(str(g["id"]))
        if p is None:
            missing += 1
            continue
        n += 1
        gt_task = _norm(g.get("task"))
        pr_task = _norm(p.get("task"))
        if pr_task == gt_task and gt_task:
            task_ok += 1
        gt_tri = g.get("triage") if isinstance(g.get("triage"), dict) else {}
        pr_tri = p.get("triage") if isinstance(p.get("triage"), dict) else {}
        # preds may have flattened fields or JSON already parsed
        if not pr_tri and any(k in p for k in ("door", "verdict", "needs_human_approval")):
            pr_tri = {k: p.get(k) for k in ("door", "verdict", "severity", "needs_human_approval", "recommended_next_step", "evidence")}
        if pr_tri:
            has_triage += 1
        if _norm(pr_tri.get("door")) == _norm(gt_tri.get("door")) and gt_tri.get("door"):
            door_ok += 1
        if bool(pr_tri.get("needs_human_approval")) == bool(gt_tri.get("needs_human_approval")):
            nha_ok += 1
        if _norm(pr_tri.get("verdict")) == _norm(gt_tri.get("verdict")) and gt_tri.get("verdict"):
            verdict_ok += 1
        if map_verdict(pr_tri.get("verdict")) and map_verdict(pr_tri.get("verdict")) == map_verdict(gt_tri.get("verdict")):
            verdict_enum_ok += 1
        if map_verdict(pr_tri.get("verdict")) in VERDICT_ENUM:
            pred_enum += 1
        doors[(_norm(gt_tri.get("door")), _norm(pr_tri.get("door")))] += 1
    def rate(c):
        return (c / n) if n else 0.0
    return {
        "n": n,
        "missing_preds": missing,
        "task_accuracy": rate(task_ok),
        "door_accuracy": rate(door_ok),
        "needs_human_approval_accuracy": rate(nha_ok),
        "verdict_exact_accuracy": rate(verdict_ok),
        "verdict_enum_accuracy": rate(verdict_enum_ok),
        "pred_verdict_enum_rate": rate(pred_enum),
        "verdict_enum_correct": verdict_enum_ok,
        "has_triage_rate": rate(has_triage),
        "task_correct": task_ok,
        "door_correct": door_ok,
        "verdict_correct": verdict_ok,
    }


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", type=Path, required=True)
    ap.add_argument("--preds", type=Path, required=True)
    args = ap.parse_args()
    print(json.dumps(score(_load(args.gold), _load(args.preds)), indent=2))
