#!/usr/bin/env python3
"""Generate hard synthetic phishing / benign cases with OpenAI (Halo partner credits).

Never prints the API key. Writes JSONL under data/generated/.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from taxonomy import TACTICS  # noqa: E402

OUT = ROOT / "data" / "generated" / "synthetic.jsonl"
USAGE = ROOT / "reports" / "openai_synthetic_usage.json"
MODEL = "gpt-4.1-mini"

BATCHES: list[dict] = [
    {
        "name": "phish_email_core",
        "n": 24,
        "instruction": (
            "Write 24 phishing or social-engineering EMAILS. Cover every Teger tactic "
            "at least once, with two examples for artificial_urgency, authority_spoofing, "
            "credential_harvesting, payment_redirection, link_manipulation and pretexting. "
            "Make them modern (2024–2026): Microsoft 365, payroll, Slack-to-email notices, "
            "package delivery, tax, vendor bank-detail changes, fake DocuSign. "
            "Fictional names and domains only (never real people's private data). "
            "Each explanation must point at concrete phrases in the message."
        ),
        "channel_hint": "email",
        "label_hint": "phish",
    },
    {
        "name": "phish_slack_sms",
        "n": 16,
        "instruction": (
            "Write 16 phishing or social-engineering messages for Slack/Teams chat or SMS "
            "(8 chat, 8 sms). Include MFA fatigue, 'IT needs you to install an update', "
            "CEO asking for gift cards over SMS, fake shipping texts, and a colleague "
            "sharing a look-alike Google Drive link. Fictional names only. "
            "Cover a mix of Teger tactics. Explanations must quote cues."
        ),
        "channel_hint": "mixed",
        "label_hint": "phish",
    },
    {
        "name": "hard_benign",
        "n": 20,
        "instruction": (
            "Write 20 BENIGN messages that a careless filter might flag as phishing. "
            "Include: a real-style calendar reminder, an internal IT password-expiry notice "
            "that does NOT ask the user to click a login link or send a password, a genuine "
            "invoice from an already-known vendor with no new bank details, a colleague "
            "following up on a document in the company drive, a shipping update from a "
            "plausible carrier domain without a odd short link, a bank balance alert that "
            "does not ask for credentials. Fictional but ordinary. label must be benign "
            "and tactics must be [\"none\"]. Explain why it is not an attack."
        ),
        "channel_hint": "mixed",
        "label_hint": "benign",
    },
]


def chat(prompt: str) -> tuple[dict, dict]:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set")
    body = {
        "model": MODEL,
        "temperature": 0.9,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You write defensive training data for an explainable phishing detector. "
                    "Reply with a JSON object {\"examples\":[...]} only. Each example has: "
                    "channel (email|sms|chat), text (the full message, including Subject/From "
                    "lines for email), label (phish|benign), tactics (list of Teger slugs), "
                    "explanation (2–4 sentences citing cues). "
                    "Valid slugs: " + ", ".join(sorted(TACTICS)) + ". "
                    "For benign use tactics [\"none\"]. No real PII. No live malware URLs; "
                    "use obvious fictional look-alike domains."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    }
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", "replace")[:500]
        raise SystemExit(f"OpenAI HTTP {e.code}: {err}") from None
    content = payload["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    usage = payload.get("usage") or {}
    return parsed, usage


def normalize_example(ex: dict, batch: str) -> dict | None:
    text = (ex.get("text") or "").strip()
    label = (ex.get("label") or "").strip().lower()
    channel = (ex.get("channel") or "email").strip().lower()
    if channel not in {"email", "sms", "chat"}:
        channel = "email"
    if label not in {"phish", "benign"} or len(text) < 20:
        return None
    tactics = ex.get("tactics") or []
    if isinstance(tactics, str):
        tactics = [tactics]
    tactics = [t.strip() for t in tactics if t]
    if label == "benign":
        tactics = ["none"]
    else:
        tactics = [t for t in tactics if t in TACTICS] or ["pretexting"]
    explanation = (ex.get("explanation") or "").strip()
    if not explanation:
        return None
    return {
        "source": f"openai-synthetic:{MODEL}:{batch}",
        "license": "synthetic-generated-for-halo-ft-hf",
        "channel": channel,
        "text": text,
        "label": label,
        "tactics": tactics,
        "explanation": explanation,
        "label_source": "openai_synthetic_gold",
    }


def main() -> int:
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        print("OPENAI_API_KEY is not set. Skipping.", file=sys.stderr)
        return 2
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    usage_acc = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0, "model": MODEL}
    for batch in BATCHES:
        prompt = (
            f"{batch['instruction']}\n\nReturn exactly {batch['n']} objects in examples. "
            f"Preferred channel: {batch['channel_hint']}. Preferred label: {batch['label_hint']}."
        )
        print(f"generating {batch['name']} ({batch['n']})...", flush=True)
        parsed, usage = chat(prompt)
        usage_acc["calls"] += 1
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage_acc[k] += int(usage.get(k) or 0)
        examples = parsed.get("examples") if isinstance(parsed, dict) else parsed
        if not isinstance(examples, list):
            print(f"  unexpected shape for {batch['name']}, skipping")
            continue
        kept = 0
        for ex in examples:
            if not isinstance(ex, dict):
                continue
            rec = normalize_example(ex, batch["name"])
            if rec:
                rows.append(rec)
                kept += 1
        print(f"  kept {kept}")
        time.sleep(0.4)
    # de-dup by text
    seen: set[str] = set()
    unique: list[dict] = []
    for r in rows:
        key = " ".join(r["text"].lower().split())
        if key in seen:
            continue
        seen.add(key)
        unique.append(r)
    with OUT.open("w", encoding="utf-8") as f:
        for i, r in enumerate(unique, 1):
            r["id"] = f"syn-{i:04d}"
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # rough USD using published gpt-4.1-mini list prices as of late 2025 (input $0.40/1M, output $1.60/1M)
    cost = usage_acc["prompt_tokens"] * 0.40 / 1_000_000 + usage_acc["completion_tokens"] * 1.60 / 1_000_000
    usage_acc["approx_usd"] = round(cost, 4)
    usage_acc["n_examples"] = len(unique)
    USAGE.parent.mkdir(parents=True, exist_ok=True)
    USAGE.write_text(json.dumps(usage_acc, indent=2))
    print(json.dumps(usage_acc, indent=2))
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
