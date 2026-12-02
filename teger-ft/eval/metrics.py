#!/usr/bin/env python3
"""Shared scoring for Teger held-out eval. Binary phish=positive."""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from taxonomy import LABELS, NONE_TACTIC, TACTICS, TACTICS_ALL, UNKNOWN_TACTIC  # noqa: E402

# TACTICS_ALL includes optional SOC slugs used on soc_agentic; official test does not emit them.
ALLOWED_TACTICS = set(TACTICS_ALL) | {NONE_TACTIC, UNKNOWN_TACTIC}
AGENT_TACTICS = (
    "autonomous_attack_agent",
    "malicious_agent_artifact",
    "agent_honeypot_deception",
    "prompt_injection_exfil",
    "agent_social_engineering",
)
FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def extract_json_obj(text: str) -> tuple[dict[str, Any] | None, str]:
    if not text or not str(text).strip():
        return None, "empty"
    s = str(text).strip()
    s = FENCE_RE.sub("", s).strip()
    start = s.find("{")
    if start < 0:
        return None, "no_object"
    depth = 0
    in_str = False
    esc = False
    end = None
    for i, ch in enumerate(s[start:], start):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end is None:
        return None, "unbalanced"
    try:
        obj = json.loads(s[start:end])
    except json.JSONDecodeError:
        return None, "decode_error"
    if not isinstance(obj, dict):
        return None, "not_object"
    return obj, "ok"


def normalize_pred(obj: dict[str, Any] | None, parse_status: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "parse_status": parse_status,
        "format_valid": False,
        "label": None,
        "tactics": [],
        "explanation": "",
        "format_errors": [],
    }
    if obj is None:
        out["format_errors"].append(parse_status)
        return out
    errs: list[str] = []
    label = obj.get("label")
    if not isinstance(label, str):
        errs.append("missing_label")
        label = None
    else:
        label = label.strip().lower()
        if label in {"malicious", "phishing", "spam", "attack"}:
            label = "phish"
        if label not in LABELS:
            errs.append(f"bad_label:{label}")
    tactics = obj.get("tactics")
    if isinstance(tactics, str):
        tactics = [tactics]
    if not isinstance(tactics, list):
        errs.append("missing_tactics")
        tactics = []
    norm_t: list[str] = []
    for t in tactics:
        if not isinstance(t, str):
            errs.append("non_string_tactic")
            continue
        slug = t.strip()
        if slug not in ALLOWED_TACTICS:
            errs.append(f"unknown_tactic:{slug}")
        norm_t.append(slug)
    explanation = obj.get("explanation")
    if not isinstance(explanation, str) or not explanation.strip():
        errs.append("missing_explanation")
        explanation = explanation if isinstance(explanation, str) else ""
    required = {"label", "tactics", "explanation"}
    if not required.issubset(set(obj.keys())):
        missing = sorted(required - set(obj.keys()))
        errs.append("missing_keys:" + ",".join(missing))
    out["label"] = label
    out["tactics"] = norm_t
    out["explanation"] = explanation
    out["format_errors"] = errs
    out["format_valid"] = (parse_status == "ok" and not errs and label in LABELS)
    # Optional SOC fields (ignored on official / core splits)
    if isinstance(obj.get("task"), str):
        out["task"] = obj.get("task")
    if isinstance(obj.get("triage"), dict):
        out["triage"] = obj.get("triage")
    else:
        flat = {k: obj[k] for k in ("door", "verdict", "severity", "needs_human_approval", "recommended_next_step", "evidence") if k in obj}
        if flat:
            out["triage"] = flat
    return out


def _prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    return {"precision": prec, "recall": rec, "f1": f1, "tp": tp, "fp": fp, "fn": fn}


def binary_scores(gold_labels: list[str], pred_labels: list[str | None]) -> dict[str, Any]:
    tp = fp = tn = fn = 0
    invalid = 0
    for g, p in zip(gold_labels, pred_labels):
        if p not in LABELS:
            invalid += 1
            # treat invalid as a missed positive / false positive depending on gold
            if g == "phish":
                fn += 1
            else:
                fp += 1
            continue
        if g == "phish" and p == "phish":
            tp += 1
        elif g == "benign" and p == "phish":
            fp += 1
        elif g == "benign" and p == "benign":
            tn += 1
        else:
            fn += 1
    n = len(gold_labels)
    n_benign = sum(1 for g in gold_labels if g == "benign")
    n_phish = n - n_benign
    prf = _prf(tp, fp, fn)
    acc = (tp + tn) / n if n else 0.0
    fpr = fp / n_benign if n_benign else 0.0
    return {
        "n": n,
        "n_phish": n_phish,
        "n_benign": n_benign,
        "accuracy": acc,
        "phish_precision": prf["precision"],
        "phish_recall": prf["recall"],
        "phish_f1": prf["f1"],
        "false_positive_rate_benign": fpr,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "invalid_or_missing_label": invalid,
    }


def tactic_scores(gold_tactics: list[list[str]], pred_tactics: list[list[str]]) -> dict[str, Any]:
    """Set-level micro/sample F1 and per-tactic recall/precision. 'none' scored separately."""
    slugs = sorted(TACTICS)
    per: dict[str, dict[str, int]] = {s: {"tp": 0, "fp": 0, "fn": 0, "support": 0} for s in slugs}
    per[NONE_TACTIC] = {"tp": 0, "fp": 0, "fn": 0, "support": 0}
    per[UNKNOWN_TACTIC] = {"tp": 0, "fp": 0, "fn": 0, "support": 0}
    sample_f1s: list[float] = []
    micro = {"tp": 0, "fp": 0, "fn": 0}

    def active(ts: list[str], include_unknown: bool) -> set[str]:
        s = set(ts)
        if not include_unknown:
            s.discard(UNKNOWN_TACTIC)
        return s

    for g, p in zip(gold_tactics, pred_tactics):
        gs = active(g, True)
        ps = active(p, True)
        # named-taxonomy set F1 (drop none/unknown for attack-tactic quality)
        g_att = {t for t in gs if t in TACTICS}
        p_att = {t for t in ps if t in TACTICS}
        tp = len(g_att & p_att)
        fp = len(p_att - g_att)
        fn = len(g_att - p_att)
        micro["tp"] += tp
        micro["fp"] += fp
        micro["fn"] += fn
        if g_att or p_att:
            sample_f1s.append(_prf(tp, fp, fn)["f1"])
        else:
            # Neither side has a named attack tactic (typical benign none/none).
            sample_f1s.append(1.0)
        for slug in set(gs) | set(ps):
            if slug not in per:
                per[slug] = {"tp": 0, "fp": 0, "fn": 0, "support": 0}
        for slug in set(gs) | set(ps):
            in_g, in_p = slug in gs, slug in ps
            if in_g:
                per[slug]["support"] += 1
            if in_g and in_p:
                per[slug]["tp"] += 1
            elif in_p and not in_g:
                per[slug]["fp"] += 1
            elif in_g and not in_p:
                per[slug]["fn"] += 1

    per_out = {}
    for slug, c in per.items():
        if c["support"] == 0 and c["fp"] == 0:
            continue
        rec = c["tp"] / c["support"] if c["support"] else 0.0
        prec = c["tp"] / (c["tp"] + c["fp"]) if (c["tp"] + c["fp"]) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        per_out[slug] = {
            "support": c["support"],
            "recall": rec,
            "precision": prec,
            "f1": f1,
            "tp": c["tp"],
            "fp": c["fp"],
            "fn": c["fn"],
        }
    return {
        "tactic_set_micro": _prf(micro["tp"], micro["fp"], micro["fn"]),
        "tactic_set_sample_f1": sum(sample_f1s) / len(sample_f1s) if sample_f1s else 0.0,
        "per_tactic": per_out,
        "agent_threat_recall": {s: per_out[s] for s in AGENT_TACTICS if s in per_out},
    }


def format_scores(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    valid = sum(1 for r in rows if r.get("format_valid"))
    statuses = Counter(r.get("parse_status") or "missing" for r in rows)
    err_c = Counter()
    for r in rows:
        for e in r.get("format_errors") or []:
            err_c[e.split(":")[0]] += 1
    return {
        "n": n,
        "format_valid": valid,
        "format_valid_rate": valid / n if n else 0.0,
        "parse_status": dict(statuses),
        "error_kinds": dict(err_c),
    }


def score_predictions(golds: list[dict[str, Any]], preds: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {str(p["id"]): p for p in preds}
    aligned_g, aligned_p = [], []
    missing = []
    for g in golds:
        p = by_id.get(str(g["id"]))
        if p is None:
            missing.append(g["id"])
            aligned_p.append(
                {
                    "id": g["id"],
                    "parse_status": "missing_pred",
                    "format_valid": False,
                    "label": None,
                    "tactics": [],
                    "explanation": "",
                    "format_errors": ["missing_pred"],
                }
            )
        else:
            if "format_valid" not in p:
                obj, st = extract_json_obj(p.get("raw") or p.get("output") or "")
                p = {**p, **normalize_pred(obj, st)}
            aligned_p.append(p)
        aligned_g.append(g)
    binary = binary_scores([g["label"] for g in aligned_g], [p.get("label") for p in aligned_p])
    tactics = tactic_scores([list(g.get("tactics") or []) for g in aligned_g], [list(p.get("tactics") or []) for p in aligned_p])
    fmt = format_scores(aligned_p)

    def slice_ids(pred) -> dict[str, Any]:
        gs = [g for g in aligned_g if pred(g)]
        if not gs:
            return {"n": 0}
        ids = {g["id"] for g in gs}
        ps = [p for g, p in zip(aligned_g, aligned_p) if g["id"] in ids]
        return {
            "n": len(gs),
            "binary": binary_scores([g["label"] for g in gs], [p.get("label") for p in ps]),
            "tactics": tactic_scores([list(g.get("tactics") or []) for g in gs], [list(p.get("tactics") or []) for p in ps]),
            "format": format_scores(ps),
        }

    teger = [g for g in aligned_g if g.get("label_source") == "teger_gold"]
    teger_rows = []
    for g in teger:
        p = next(p for gg, p in zip(aligned_g, aligned_p) if gg["id"] == g["id"])
        gold_t = list(g.get("tactics") or [])
        pred_t = list(p.get("tactics") or [])
        teger_rows.append(
            {
                "id": g["id"],
                "gold_label": g["label"],
                "pred_label": p.get("label"),
                "gold_tactics": gold_t,
                "pred_tactics": pred_t,
                "label_ok": p.get("label") == g["label"],
                "tactic_hit": bool(set(gold_t) & set(pred_t)),
                "format_valid": bool(p.get("format_valid")),
            }
        )

    return {
        "n_gold": len(aligned_g),
        "missing_predictions": missing,
        "binary": binary,
        "tactics": tactics,
        "format": fmt,
        "slices": {
            "teger_gold": {
                **slice_ids(lambda g: g.get("label_source") == "teger_gold"),
                "items": teger_rows,
            },
            "agent_threat_gold": slice_ids(lambda g: g.get("label_source") == "openai_synthetic_gold_agent_threats"),
            "openai_synthetic_gold": slice_ids(lambda g: g.get("label_source") == "openai_synthetic_gold"),
            "annotated_tactics": slice_ids(lambda g: g.get("label_source") == "gold_binary+annotated_tactics"),
            "weak_tactics": slice_ids(lambda g: g.get("label_source") == "gold_binary+weak_tactics"),
        },
    }


def load_raw(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open() as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows
