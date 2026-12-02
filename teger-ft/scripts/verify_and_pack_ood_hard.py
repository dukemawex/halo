#!/usr/bin/env python3
"""Verify ood_hard labels with gpt-4.1, near-dup filter vs R3 train, pack the eval set."""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from taxonomy import TACTICS, NONE_TACTIC  # noqa: E402

OUT_DIR = ROOT / "data" / "ood_hard"
GEN = OUT_DIR / "generated_raw.jsonl"
AFRI = OUT_DIR / "afriscam_synthetic.jsonl"
VERIFIED = OUT_DIR / "verified.jsonl"
DROPPED = OUT_DIR / "exclusions.jsonl"
PACKED = OUT_DIR / "ood_hard.raw.jsonl"
META = OUT_DIR / "ood_hard_meta.json"
USAGE = ROOT / "reports" / "openai_ood_hard_verify_usage.json"
VERIFY_MODEL = "gpt-4.1"
CHAR_DROP = 0.9
ALLOWED = set(TACTICS) | {NONE_TACTIC, "unknown"}
WS = re.compile(r"\s+")
LIVE_URL = re.compile(r"https?://[^\s]+", re.I)


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def dump_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


def chat_openai(messages: list[dict], temperature: float = 0.0) -> tuple[dict, dict]:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set")
    body = {
        "model": VERIFY_MODEL,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
        "messages": messages,
    }
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"OpenAI HTTP {e.code}: {err}") from None
    content = payload["choices"][0]["message"]["content"]
    return json.loads(content), payload.get("usage") or {}


def defang_text(text: str) -> str:
    """Replace any live-looking http(s) hosts with .example, keep path."""

    def _sub(m: re.Match) -> str:
        url = m.group(0)
        # already fake
        if any(s in url.lower() for s in (".example", ".invalid", "example.com", "example.ng", "example.ke", "example.za", "example.co")):
            return url
        # rewrite host
        url = re.sub(r"https?://", "https://", url, count=1, flags=re.I)
        url = re.sub(r"https://([^/\s]+)", r"https://\1.invalid.example", url, count=1, flags=re.I)
        return url

    return LIVE_URL.sub(_sub, text)


def verify_one(row: dict) -> tuple[dict, dict]:
    sys_msg = (
        "You are a strict defensive reviewer of phishing-detection eval items, including request logs, traces, and alert summaries. Benign operational traffic (crawlers, uptime monitors, CI bursts, SSRF-safe link previews, VPN users, legitimate bulk signups) must stay benign. "
        "Given one message, return JSON with keys: "
        "agree (bool — whether the proposed label is correct), "
        "label (phish or benign — your judgement), "
        "tactics (array of slugs; use [\"none\"] if benign), "
        "explanation (one or two sentences), "
        "reason (short reason if you disagree or would drop), "
        "drop (bool — true if the item is too ambiguous, contains real PII, a live malicious URL, "
        "or is not suitable as gold). "
        "Valid slugs: " + ", ".join(sorted(TACTICS)) + "."
    )
    user = json.dumps(
        {
            "proposed_label": row["label"],
            "proposed_tactics": row.get("tactics"),
            "language": row.get("language"),
            "channel": row.get("channel"),
            "text": row["text"],
        },
        ensure_ascii=False,
    )
    parsed, usage = chat_openai(
        [{"role": "system", "content": sys_msg}, {"role": "user", "content": user}]
    )
    return parsed, usage


def already_verified_keys(path: Path) -> set[str]:
    keys = set()
    for r in load_jsonl(path):
        keys.add(WS.sub(" ", (r.get("text") or "").lower()))
    return keys


def run_verify(rows: list[dict]) -> list[dict]:
    done_keys = already_verified_keys(VERIFIED)
    usage_acc = {
        "model": VERIFY_MODEL,
        "calls": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "failed": 0,
        # gpt-4.1 list: $2 / $8 per 1M as of late 2025; recorded exactly from usage tokens
        "approx_usd_rate_prompt": 2.0,
        "approx_usd_rate_completion": 8.0,
    }
    if USAGE.exists():
        try:
            usage_acc.update(json.loads(USAGE.read_text()))
        except Exception:
            pass
    pending = [r for r in rows if WS.sub(" ", r["text"].lower()) not in done_keys]
    print(f"verify already={len(done_keys)} pending={len(pending)}", flush=True)
    out_f = VERIFIED.open("a", encoding="utf-8")
    drop_f = DROPPED.open("a", encoding="utf-8")
    kept_new = 0
    for i, row in enumerate(pending, 1):
        parsed = None
        usage = {}
        for attempt in range(3):
            try:
                parsed, usage = verify_one(row)
                break
            except Exception as exc:
                print(f"  retry {i} {attempt+1}: {exc}", flush=True)
                time.sleep(1.5 + attempt * 2)
        usage_acc["calls"] = int(usage_acc.get("calls") or 0) + 1
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage_acc[k] = int(usage_acc.get(k) or 0) + int(usage.get(k) or 0)
        if parsed is None:
            usage_acc["failed"] = int(usage_acc.get("failed") or 0) + 1
            row = {**row, "verify_status": "failed", "exclude_reason": "verifier_error"}
            drop_f.write(json.dumps(row, ensure_ascii=False) + "\n")
            USAGE.write_text(json.dumps(usage_acc, indent=2))
            continue
        vlabel = str(parsed.get("label") or "").strip().lower()
        if vlabel in {"spam", "smishing", "scam", "fraud"}:
            vlabel = "phish"
        if vlabel not in {"phish", "benign"}:
            vlabel = row["label"]
        drop = bool(parsed.get("drop"))
        agree = parsed.get("agree")
        if agree is None:
            agree = vlabel == row["label"]
        rec = {**row, "text": defang_text(row["text"])}
        rec["verifier"] = VERIFY_MODEL
        rec["verifier_agree"] = bool(agree)
        rec["verifier_reason"] = str(parsed.get("reason") or "")[:400]
        if drop or vlabel not in {"phish", "benign"}:
            rec["verify_status"] = "drop"
            rec["exclude_reason"] = rec["verifier_reason"] or "verifier_drop"
            drop_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        else:
            if not agree:
                rec["label"] = vlabel
                rec["verify_status"] = "relabel"
            else:
                rec["verify_status"] = "agree"
            vt = parsed.get("tactics") or rec.get("tactics")
            if isinstance(vt, str):
                vt = [vt]
            vt = [t for t in (vt or []) if t in ALLOWED]
            if rec["label"] == "benign":
                vt = [NONE_TACTIC]
            elif not vt or vt == [NONE_TACTIC]:
                vt = rec.get("tactics") or ["pretexting"]
            rec["tactics"] = vt
            if parsed.get("explanation") and len(str(parsed["explanation"])) >= 20:
                rec["explanation"] = WS.sub(" ", str(parsed["explanation"]))[:320]
            rec["label_source"] = rec.get("label_source", "") + f"+{VERIFY_MODEL}"
            out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            kept_new += 1
        if i % 10 == 0 or i == len(pending):
            prompt_cost = usage_acc["prompt_tokens"] * 2.0 / 1_000_000
            comp_cost = usage_acc["completion_tokens"] * 8.0 / 1_000_000
            usage_acc["approx_usd"] = round(prompt_cost + comp_cost, 4)
            USAGE.write_text(json.dumps(usage_acc, indent=2))
            print(f"  verified {i}/{len(pending)} kept_new={kept_new} approx_usd={usage_acc['approx_usd']}", flush=True)
        time.sleep(0.15)
    out_f.close()
    drop_f.close()
    prompt_cost = usage_acc["prompt_tokens"] * 2.0 / 1_000_000
    comp_cost = usage_acc["completion_tokens"] * 8.0 / 1_000_000
    usage_acc["approx_usd"] = round(prompt_cost + comp_cost, 4)
    USAGE.write_text(json.dumps(usage_acc, indent=2))
    print("verify done", json.dumps({k: usage_acc[k] for k in usage_acc}, indent=2))
    return load_jsonl(VERIFIED)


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


def pack(rows: list[dict]) -> None:
    train = load_jsonl(ROOT / "data/processed_r3/train.raw.jsonl")
    tr_norm = [WS.sub(" ", (r.get("text") or "").strip().lower()) for r in train if r.get("label") in {"phish", "benign"}]
    te_norm = [WS.sub(" ", (r.get("text") or "").strip().lower()) for r in rows]
    print(f"near-dup vs {len(tr_norm)} train rows, threshold {CHAR_DROP}...", flush=True)
    sims = max_cosine(te_norm, tr_norm)
    kept, dropped = [], []
    seen = set()
    for r, s, key in zip(rows, sims, te_norm):
        r = {**r, "max_char_cosine_vs_r3_train": float(s)}
        if key in seen:
            r["exclude_reason"] = "internal_duplicate"
            dropped.append(r)
            continue
        if s >= CHAR_DROP:
            r["exclude_reason"] = f"char_cosine_{s:.3f}_ge_{CHAR_DROP}"
            dropped.append(r)
            continue
        seen.add(key)
        kept.append(r)
    # stable ids
    kept.sort(key=lambda r: (r.get("label") or "", r.get("language") or "", r.get("theme") or "", r.get("text") or ""))
    packed = []
    for i, r in enumerate(kept, 1):
        packed.append(
            {
                "id": f"ood-hard-{i:04d}",
                "source": r.get("source"),
                "license": r.get("license"),
                "channel": r.get("channel") or "sms",
                "text": r["text"],
                "label": r["label"],
                "tactics": r.get("tactics") or (["none"] if r["label"] == "benign" else ["unknown"]),
                "explanation": r.get("explanation") or "",
                "label_source": r.get("label_source"),
                "split": "ood_hard",
                "language": r.get("language") or "en",
                "slices": r.get("slices") or [],
                "theme": r.get("theme") or "",
                "country": r.get("country") or "",
                "generator": r.get("generator"),
                "verifier": r.get("verifier"),
                "verify_status": r.get("verify_status"),
                "year_era": r.get("year_era") or "2023-2026",
                "extra": {
                    "batch": r.get("batch"),
                    "max_char_cosine_vs_r3_train": r.get("max_char_cosine_vs_r3_train"),
                    "afriscam_id": r.get("afriscam_id"),
                    "verifier_agree": r.get("verifier_agree"),
                },
            }
        )
    dump_jsonl(PACKED, packed)
    if dropped:
        existing = load_jsonl(DROPPED)
        dump_jsonl(DROPPED, existing + dropped)
    def count_slice(name):
        return sum(1 for r in packed if name in (r.get("slices") or []))

    meta = {
        "n": len(packed),
        "n_phish": sum(r["label"] == "phish" for r in packed),
        "n_benign": sum(r["label"] == "benign" for r in packed),
        "n_dropped_near_dup_or_internal": len(dropped),
        "char_cosine_threshold": CHAR_DROP,
        "by_slice": {s: count_slice(s) for s in ("modern", "african", "non_english", "agent_intrusion")},
        "by_language": dict(Counter(r["language"] for r in packed)),
        "by_source": dict(Counter(r["source"] for r in packed)),
        "by_label_source": dict(Counter(r.get("label_source") for r in packed)),
        "by_verify_status": dict(Counter(r.get("verify_status") for r in packed)),
        "by_channel": dict(Counter(r.get("channel") for r in packed)),
        "by_theme": dict(Counter(r.get("theme") for r in packed)),
        "generator": "meta-llama/llama-3.3-70b-instruct via OpenRouter (synthetics); Afrieval/AfriScam CC-BY-4.0 synthetics",
        "verifier": VERIFY_MODEL,
        "eval_only": True,
        "note": "Held-out harder test. Never used for training. See data/ood_hard/SOURCE_NOTES.md.",
    }
    META.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(json.dumps(meta, indent=2, ensure_ascii=False))
    print("wrote", PACKED, "n=", len(packed), "dropped_here", len(dropped))


def main() -> int:
    gen = load_jsonl(GEN)
    afri = load_jsonl(AFRI)
    print(f"inputs generated={len(gen)} afriscam={len(afri)}")
    if not gen and not afri:
        raise SystemExit("no inputs — run generate_ood_hard.py first")
    verified = run_verify(gen + afri)
    pack(verified)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
