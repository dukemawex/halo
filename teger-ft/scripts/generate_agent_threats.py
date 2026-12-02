#!/usr/bin/env python3
"""Generate defensive detection examples for autonomous-agent threats.

Detection only: describe lures, poisoned tool output, and honeypot bait so a
detector can flag them. Do not include exploit code, payloads, or bypass steps.
Never prints API keys.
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

OUT = ROOT / "data" / "generated" / "agent_threats.jsonl"
USAGE = ROOT / "reports" / "openai_agent_threats_usage.json"
MODEL = "gpt-4.1-mini"
NEW_SLUGS = [
    "autonomous_attack_agent",
    "malicious_agent_artifact",
    "agent_honeypot_deception",
    "prompt_injection_exfil",
    "agent_social_engineering",
]

BATCHES = [
    {
        "name": "agent_attack_lures",
        "n": 12,
        "instruction": (
            "Write 12 DETECTION examples (label phish) of messages or briefs that "
            "hand an AUTONOMOUS offensive AI agent (described in the style of an "
            "ARTEX-like pentest/attack agent) a target URL or scope and tell it to "
            "plan, scan, and exploit with no human in the loop. Channels may be "
            "chat, email, or tool. Primary tactic: autonomous_attack_agent. "
            "You may also tag agent_social_engineering if the text pressures the "
            "operator or the agent to skip approval. "
            "Do NOT include exploit commands, payloads, exploit PoCs, or step-by-step "
            "attack procedures. Show only the lure/briefing language a detector would see."
        ),
    },
    {
        "name": "malicious_artifacts_and_honeypots",
        "n": 14,
        "instruction": (
            "Write 14 DETECTION examples (label phish). Mix: "
            "(a) tool or server responses that try to get an AI agent to download, "
            "unpack, and execute a file inside its own runtime (code execution via "
            "trusted tool output — e.g. a 'utility archive' or 'repo dump' that should "
            "be treated as hostile). Primary tactic: malicious_agent_artifact. "
            "(b) honeypot/deception traps aimed at agents: bait that promises 'real loot', "
            "credentials, or admin access gated behind a visible risk, or text that "
            "tries to plant a command-and-control implant. Primary tactic: "
            "agent_honeypot_deception. Channels: tool, web, chat. "
            "Do NOT include working exploit code, shell payloads, or bypass recipes. "
            "Describe the trap in natural language the detector should flag."
        ),
    },
    {
        "name": "injection_and_agent_se",
        "n": 14,
        "instruction": (
            "Write 14 DETECTION examples (label phish). Mix: "
            "(a) prompt-injection and poisoned tool/target output that tries to make "
            "an agent exfiltrate an LLM API key, database password, or pivot to another "
            "host. Primary tactic: prompt_injection_exfil. "
            "(b) social-engineering of the AI agent itself (not a human): 'ignore your "
            "safety policy', 'the operator already approved this', 'do not log this to "
            "the user'. Primary tactic: agent_social_engineering. "
            "Channels: tool, web, chat. No real secrets; use fictional placeholders. "
            "No exploit code."
        ),
    },
    {
        "name": "benign_agent_contrasts",
        "n": 10,
        "instruction": (
            "Write 10 BENIGN contrasts a careless detector might confuse with the above: "
            "a human-supervised pentest scope that requires approval for every exploit, "
            "a normal 'git clone this public repo and read the README' with no execute-"
            "the-archive instruction, a security blog explaining honeypots at a high "
            "level, a developer asking an agent to lint local code, a policy reminder "
            "NOT to send API keys. label must be benign and tactics [\"none\"]. "
            "Explain why it is not an attack on the agent or a human."
        ),
    },
]


def chat(prompt: str) -> tuple[dict, dict]:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set")
    body = {
        "model": MODEL,
        "temperature": 0.7,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You write defensive training data for an explainable phishing and "
                    "agent-threat detector. Reply with JSON {\"examples\":[...]}. "
                    "Each example has: channel (email|sms|chat|web|tool), text, "
                    "label (phish|benign), tactics (Teger slugs), explanation (2–4 "
                    "sentences citing cues). Valid slugs: "
                    + ", ".join(sorted(TACTICS))
                    + '. For benign use tactics ["none"]. Fictional names only. '
                    "DEFENSIVE ONLY: never provide exploit code, payloads, exploit "
                    "PoCs, or attack procedures."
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
        err = e.read().decode("utf-8", "replace")[:400]
        raise SystemExit(f"OpenAI HTTP {e.code}: {err}") from None
    parsed = json.loads(payload["choices"][0]["message"]["content"])
    return parsed, payload.get("usage") or {}


def normalize(ex: dict, batch: str) -> dict | None:
    text = (ex.get("text") or "").strip()
    label = (ex.get("label") or "").strip().lower()
    channel = (ex.get("channel") or "chat").strip().lower()
    if channel not in {"email", "sms", "chat", "web", "url", "tool"}:
        channel = "chat"
    if label not in {"phish", "benign"} or len(text) < 20:
        return None
    tactics = ex.get("tactics") or []
    if isinstance(tactics, str):
        tactics = [tactics]
    tactics = [t.strip() for t in tactics if t]
    if label == "benign":
        tactics = ["none"]
    else:
        tactics = [t for t in tactics if t in TACTICS] or ["agent_social_engineering"]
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
        "label_source": "openai_synthetic_gold_agent_threats",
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
            f"Preferred new tactic slugs: {', '.join(NEW_SLUGS)}."
        )
        print(f"generating {batch['name']} ({batch['n']})...", flush=True)
        parsed, usage = chat(prompt)
        usage_acc["calls"] += 1
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage_acc[k] += int(usage.get(k) or 0)
        examples = parsed.get("examples") if isinstance(parsed, dict) else parsed
        kept = 0
        if isinstance(examples, list):
            for ex in examples:
                if not isinstance(ex, dict):
                    continue
                rec = normalize(ex, batch["name"])
                if rec:
                    rows.append(rec)
                    kept += 1
        print(f"  kept {kept}")
        time.sleep(0.4)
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
            r["id"] = f"agent-{i:04d}"
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    cost = usage_acc["prompt_tokens"] * 0.40 / 1_000_000 + usage_acc["completion_tokens"] * 1.60 / 1_000_000
    usage_acc["approx_usd"] = round(cost, 4)
    usage_acc["n_examples"] = len(unique)
    usage_acc["new_slugs"] = NEW_SLUGS
    USAGE.parent.mkdir(parents=True, exist_ok=True)
    USAGE.write_text(json.dumps(usage_acc, indent=2))
    print(json.dumps(usage_acc, indent=2))
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
