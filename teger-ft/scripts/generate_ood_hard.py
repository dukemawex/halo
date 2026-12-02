#!/usr/bin/env python3
"""Generate ood_hard synthetics with Llama 3.3 70B (OpenRouter) and import AfriScam synthetics.

Resumable: completed batch names in generated_raw.jsonl are skipped.
Never prints API keys. Eval-only, defensive data.
"""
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from ood_hard_batches import (  # noqa: E402
    BATCHES, AGENT_BATCHES, DEFENSE, DEFENSE_LOG, TACTIC_HINT, TACTIC_HINT_EXTENDED,
)
from taxonomy import TACTICS, NONE_TACTIC  # noqa: E402

OUT_DIR = ROOT / "data" / "ood_hard"
GEN_PATH = OUT_DIR / "generated_raw.jsonl"
AFRI_PATH = OUT_DIR / "afriscam_synthetic.jsonl"
USAGE_PATH = ROOT / "reports" / "openrouter_ood_hard_usage.json"
MODEL = "meta-llama/llama-3.3-70b-instruct"
ALLOWED = set(TACTICS) | {NONE_TACTIC, "unknown"}

WS = re.compile(r"\s+")


def extract_json(text: str):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I).strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", text)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    m = re.search(r"\[[\s\S]*\]", text)
    if m:
        try:
            return {"examples": json.loads(m.group(0))}
        except Exception:
            pass
    raise ValueError("could not parse JSON from model output")


def chat_openrouter(messages: list[dict], temperature: float = 0.8, max_tokens: int = 4000) -> tuple[dict, dict]:
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise SystemExit("OPENROUTER_API_KEY is not set")
    body = {
        "model": MODEL,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": messages,
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/dukemawex/halo",
            "X-Title": "Teger Halo ood_hard eval set",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"OpenRouter HTTP {e.code}: {err}") from None
    content = (payload.get("choices") or [{}])[0].get("message", {}).get("content") or ""
    return extract_json(content), payload.get("usage") or {}


def import_afriscam() -> list[dict]:
    from huggingface_hub import hf_hub_download

    path = hf_hub_download("Afrieval/AfriScam", "data/afriscam-v0.1.jsonl", repo_type="dataset")
    rows = []
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("record_origin") != "synthetic":
            continue
        text = (r.get("message_text_redacted") or "").strip()
        if len(text) < 20:
            continue
        langs = r.get("language_tags") or ["en"]
        primary_lang = langs[0] if langs else "en"
        slices = ["african"]
        if any(x in {"sw", "pcm", "fr", "yo", "ha", "ig", "pt", "ar"} for x in langs):
            slices.append("non_english")
        rec = {
            "batch": "afriscam_synthetic",
            "source": "Afrieval/AfriScam (synthetic, CC-BY-4.0)",
            "license": "cc-by-4.0",
            "generator": "Afrieval/AfriScam",
            "channel": "sms" if "sms" in str(r.get("source_type") or "").lower() else "chat",
            "text": text,
            "label": "phish",
            "tactics": ["authority_spoofing", "pretexting"] if "impersonation" in str(r.get("category") or "").lower() else ["pretexting"],
            "explanation": (
                f"AfriScam synthetic typifies {r.get('scam_type') or r.get('subtype') or 'a fraud lure'} "
                f"({r.get('category')}). Text is already redacted by the source."
            ),
            "language": primary_lang,
            "slices": slices,
            "theme": (r.get("subtype") or r.get("scam_type") or "african_scam").lower().replace(" ", "_")[:48],
            "country": r.get("country") or "KE",
            "label_source": "afriscam_synthetic_pending_review",
            "afriscam_id": r.get("observation_id"),
            "afriscam_review_status": r.get("review_status"),
            "year_era": "2023-2026",
        }
        rows.append(rec)
    AFRI_PATH.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n")
    print(f"wrote {len(rows)} AfriScam synthetics to {AFRI_PATH}", flush=True)
    return rows


def done_batches(path: Path) -> set[str]:
    if not path.exists():
        return set()
    names = set()
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            names.add(json.loads(line)["batch"])
        except Exception:
            continue
    return names


def normalize(ex: dict, batch: dict) -> dict | None:
    text = WS.sub(" ", (ex.get("text") or "").strip())
    if len(text) < 25:
        return None
    label = (ex.get("label") or batch["label"]).strip().lower()
    if label in {"spam", "smishing", "scam", "fraud"}:
        label = "phish"
    if label in {"ham", "legit", "legitimate", "ok"}:
        label = "benign"
    if label not in {"phish", "benign"}:
        return None
    # force the requested label; verifier may later disagree
    label = batch["label"]
    channel = (ex.get("channel") or batch["channel"].split(",")[0]).strip().lower()
    if channel not in {"email", "sms", "chat", "web", "url", "tool", "voice", "log", "synthetic"}:
        channel = batch["channel"].split(",")[0].strip()
    tactics = ex.get("tactics") or []
    if isinstance(tactics, str):
        tactics = [tactics]
    tactics = [t.strip() for t in tactics if isinstance(t, str) and t.strip() in ALLOWED]
    if label == "benign":
        tactics = [NONE_TACTIC]
    elif not tactics:
        tactics = ["pretexting"]
    if label == "phish" and tactics == [NONE_TACTIC]:
        tactics = ["pretexting"]
    explanation = WS.sub(" ", (ex.get("explanation") or "").strip())
    if len(explanation) < 20:
        explanation = "Cue: the message asks for a sensitive action or, if benign, it does not."
    if len(explanation) > 320:
        explanation = explanation[:317].rsplit(" ", 1)[0] + "."
    lang = (ex.get("language") or batch["language"]).strip().lower()
    return {
        "batch": batch["name"],
        "source": f"openrouter-synthetic:{MODEL}:ood_hard:{batch['name']}",
        "license": "synthetic-generated-for-halo-ft-hf-eval",
        "generator": MODEL,
        "channel": channel,
        "text": text,
        "label": label,
        "tactics": tactics,
        "explanation": explanation,
        "language": lang,
        "slices": list(batch["slices"]),
        "theme": batch["theme"],
        "country": batch.get("country") or "",
        "label_source": "llama33_synthetic_unverified",
        "year_era": "2023-2026",
    }


def generate_batch(batch: dict) -> list[dict]:
    n = batch["n"]
    agent = "agent_intrusion" in (batch.get("slices") or [])
    hint = TACTIC_HINT_EXTENDED if agent else TACTIC_HINT
    defense = DEFENSE_LOG if agent else DEFENSE
    user = (
        f"Write exactly {n} {'phishing / social-engineering' if batch['label']=='phish' else 'BENIGN, legitimate'} "
        f"examples for a held-out detector eval.\n"
        f"Language: {batch['language']}. Channels (choose among): {batch['channel']}. "
        f"Requested label for EVERY example: {batch['label']}.\n"
        f"{batch['instruction']}\n\n"
        f"{hint}\n{defense}\n\n"
        "Return JSON {\"examples\":[...]} only. Each example must have: "
        "channel, text, label, language, tactics (array of slugs), explanation "
        "(one or two sentences quoting a concrete cue)."
    )
    parsed, usage = chat_openrouter(
        [
            {
                "role": "system",
                "content": (
                    "You write compact defensive evaluation data for a phishing and "
                    "social-engineering detector covering email, SMS, chat, tool output, "
                    "and request logs or alert summaries. Reply with JSON only. "
                    "Never include working exploits, payloads, or evasion how-tos."
                ),
            },
            {"role": "user", "content": user},
        ]
    )
    examples = parsed.get("examples") if isinstance(parsed, dict) else parsed
    kept = []
    if isinstance(examples, list):
        for ex in examples:
            if isinstance(ex, dict):
                rec = normalize(ex, batch)
                if rec:
                    kept.append(rec)
    return kept, usage


def main() -> int:
    if not os.environ.get("OPENROUTER_API_KEY", "").strip():
        raise SystemExit("OPENROUTER_API_KEY is not set")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    import_afriscam()

    already = done_batches(GEN_PATH)
    usage_acc = {
        "model": MODEL,
        "calls": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "cost_usd": 0.0,
        "failed": [],
        "per_batch": {},
    }
    if USAGE_PATH.exists():
        try:
            usage_acc.update(json.loads(USAGE_PATH.read_text()))
            usage_acc.setdefault("failed", [])
            usage_acc.setdefault("per_batch", {})
        except Exception:
            pass

    all_batches = list(BATCHES) + list(AGENT_BATCHES)
    pending = [b for b in all_batches if b["name"] not in already]
    print(f"batches already done={len(already)} pending={len(pending)}", flush=True)
    for i, batch in enumerate(pending, 1):
        print(f"[{i}/{len(pending)}] {batch['name']} n={batch['n']} {batch['label']} {batch['language']}...", flush=True)
        kept = []
        usage = {}
        for attempt in range(3):
            try:
                kept, usage = generate_batch(batch)
                if kept:
                    break
                print(f"  empty parse, retry {attempt+1}", flush=True)
            except Exception as exc:
                print(f"  retry {attempt+1}: {exc}", flush=True)
                time.sleep(2 + attempt * 2)
        if not kept:
            usage_acc["failed"].append(batch["name"])
            USAGE_PATH.write_text(json.dumps(usage_acc, indent=2))
            continue
        usage_acc["calls"] = int(usage_acc.get("calls") or 0) + 1
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage_acc[k] = int(usage_acc.get(k) or 0) + int(usage.get(k) or 0)
        # OpenRouter may report cost
        cost = usage.get("cost") or usage.get("total_cost")
        if cost is not None:
            try:
                usage_acc["cost_usd"] = float(usage_acc.get("cost_usd") or 0) + float(cost)
            except Exception:
                pass
        usage_acc["per_batch"][batch["name"]] = {"kept": len(kept), "usage": usage}
        with GEN_PATH.open("a", encoding="utf-8") as f:
            for rec in kept:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        USAGE_PATH.write_text(json.dumps(usage_acc, indent=2))
        print(f"  kept {len(kept)} running_cost={usage_acc.get('cost_usd')}", flush=True)
        time.sleep(0.4)

    n_gen = sum(1 for l in GEN_PATH.read_text().splitlines() if l.strip()) if GEN_PATH.exists() else 0
    print(json.dumps({k: usage_acc[k] for k in usage_acc if k != "per_batch"}, indent=2))
    print(f"generated_raw lines={n_gen} failed={usage_acc.get('failed')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
