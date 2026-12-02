#!/usr/bin/env python3
"""Heuristic scoring for the short general-ability probe. No LLM judge."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


def _norm(s: str) -> str:
    return (s or "").strip()


def score_item(raw: str, accept: dict[str, Any]) -> bool:
    text = _norm(raw)
    typ = accept.get("type")
    fold = text.lower().strip().strip("`").strip('"').strip("'")
    if typ == "exact_fold":
        if accept.get("case") == "upper_exact":
            return text.strip().strip('"').strip("'") == accept["value"].upper()
        return fold.rstrip(".") == accept["value"].lower().rstrip(".")
    if typ == "contains_all":
        return all(n.lower() in fold for n in accept.get("needles") or [])
    if typ == "contains_any":
        return any(n.lower() in fold for n in accept.get("needles") or [])
    if typ == "regex":
        return re.search(accept["pattern"], text, flags=re.I | re.S) is not None
    if typ == "lines_prefix":
        lines = [ln for ln in text.splitlines() if ln.strip()]
        # allow a short preface; count lines that start with the prefix
        pref = accept.get("prefix") or "- "
        bullets = [ln for ln in lines if ln.startswith(pref)]
        if len(bullets) != int(accept.get("n") or 0):
            # also accept if the whole answer is exactly n such lines plus optional blanks
            if len(lines) != int(accept.get("n") or 0) or not all(ln.startswith(pref) for ln in lines):
                return False
            bullets = lines
        body = " ".join(bullets).lower()
        needles = accept.get("must_include_any") or []
        return (not needles) or all(n.lower() in body for n in needles) or sum(n.lower() in body for n in needles) >= min(2, len(needles))
    if typ == "json_keys":
        s = text
        s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s.strip(), flags=re.I)
        try:
            start, end = s.find("{"), s.rfind("}")
            obj = json.loads(s[start : end + 1])
        except Exception:
            return False
        if not isinstance(obj, dict):
            return False
        if not all(k in obj for k in accept.get("keys") or []):
            return False
        if "name" in accept and str(obj.get("name")).strip() != str(accept["name"]):
            return False
        if "age" in accept:
            try:
                if int(obj.get("age")) != int(accept["age"]):
                    return False
            except Exception:
                return False
        return True
    if typ == "one_word":
        word = re.sub(r"[^A-Za-z\-']", " ", text).split()
        return len(word) == 1 and len(word[0]) >= 2
    return False


def score_probe(items: list[dict], preds: list[dict]) -> dict:
    by_id = {str(p["id"]): p for p in preds}
    rows = []
    for it in items:
        p = by_id.get(str(it["id"])) or {}
        raw = p.get("raw") or p.get("output") or ""
        ok = score_item(raw, it.get("accept") or {})
        rows.append(
            {
                "id": it["id"],
                "category": it.get("category"),
                "ok": ok,
                "raw": raw[:500],
            }
        )
    n = len(rows)
    by_cat = Counter(r["category"] for r in rows)
    ok_cat = Counter(r["category"] for r in rows if r["ok"])
    return {
        "n": n,
        "n_correct": sum(1 for r in rows if r["ok"]),
        "accuracy": (sum(1 for r in rows if r["ok"]) / n) if n else 0.0,
        "by_category": {
            c: {"n": by_cat[c], "correct": ok_cat[c], "accuracy": ok_cat[c] / by_cat[c] if by_cat[c] else 0.0}
            for c in sorted(by_cat)
        },
        "items": rows,
    }


def load_probe(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
