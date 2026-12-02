#!/usr/bin/env python3
"""Heuristic scoring for the short general-ability probe. No LLM judge."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any



def _last_number(s: str) -> str | None:
    """Normalize the last number in a GSM8K-style answer (#### 42 or free text)."""
    if not s:
        return None
    # prefer official #### marker when present
    m = re.search(r"####\s*([-]?[0-9][0-9,]*(?:\.[0-9]+)?)", s)
    if m:
        return m.group(1).replace(",", "")
    nums = re.findall(r"[-]?[0-9][0-9,]*(?:\.[0-9]+)?", s.replace(",", ""))
    if not nums:
        return None
    return nums[-1].replace(",", "")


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
    if typ == "gsm8k_number":
        pred_n = _last_number(text)
        gold_n = _last_number(str(accept.get("value", "")))
        return pred_n is not None and gold_n is not None and pred_n == gold_n
    if typ == "arc_choice":
        gold = str(accept.get("value") or "").strip().upper()
        m = re.search(r"(?:final\s+)?answer\s*(?:is|:)?\s*([A-D])\b", text, flags=re.I)
        if m:
            return m.group(1).upper() == gold
        first = ""
        for ln in text.splitlines():
            if ln.strip():
                first = ln.strip().strip('`"\'')
                break
        if first and first[0].upper() == gold and re.match(r"^[A-D](?:[.)\:]|\s|$)", first, flags=re.I):
            return True
        choice_text = (accept.get("choice_text") or "").strip().lower()
        if choice_text and len(choice_text) >= 8 and choice_text in fold:
            return True
        return False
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
