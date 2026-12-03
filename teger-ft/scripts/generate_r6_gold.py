#!/usr/bin/env python3
"""Generate R6 gold: official/non-English benign and one_way SOC items with closed verdict enum.

Resumable: completed batch names in generated_raw.jsonl are skipped.
Never prints API keys. Defensive training data only.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from r6_gold_batches import BATCHES  # noqa: E402
from r4_gold_batches import BENIGN_RULE, DEFENSE, DEFENSE_LOG, TACTIC_HINT  # noqa: E402
from taxonomy import TACTICS_ALL, NONE_TACTIC, SOC_VERDICTS, SOC_DOORS, SOC_TASKS  # noqa: E402

OUT_DIR = ROOT / "data" / "r6" / "gold"
GEN_PATH = OUT_DIR / "generated_raw.jsonl"
USAGE_PATH = ROOT / "reports" / "openai_r6_gold_usage.json"
MODEL = "gpt-4.1"
ALLOWED = set(TACTICS_ALL) | {NONE_TACTIC, "unknown"}
FILL_BATCHES = []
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
    raise ValueError("could not parse JSON from model output")


def chat_openai(messages: list[dict], temperature: float = 0.8, max_tokens: int = 8000) -> tuple[dict, dict]:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set")
    body = {
        "model": MODEL,
        "temperature": temperature,
        "max_tokens": max_tokens,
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
    content = (payload.get("choices") or [{}])[0].get("message", {}).get("content") or ""
    return extract_json(content), payload.get("usage") or {}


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
    # Keep the requested batch label; the verifier / hand pass may later disagree.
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
        explanation = (
            "Cue: this is an official receipt or notice with no secret or payment CTA."
            if label == "benign"
            else "Cue: the message asks for a sensitive action."
        )
    if len(explanation) > 320:
        explanation = explanation[:317].rsplit(" ", 1)[0] + "."
    lang = (ex.get("language") or batch["language"].split(",")[0]).strip().lower()
    if lang not in {"en", "fr", "es", "ar", "ig", "sw", "pcm", "pt", "yo", "ha"}:
        lang = batch["language"].split(",")[0].strip()
    rec = {
        "batch": batch["name"],
        "source": f"openai-synthetic:{MODEL}:r6_gold:{batch['name']}",
        "license": "synthetic-generated-for-halo-ft-hf-train",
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
        "label_source": "gpt41_synthetic_unverified",
        "year_era": "2023-2026",
        "task": batch.get("task") or "",
        "triage": {},
    }
    if rec["task"]:
        verdict = (ex.get("verdict") or batch.get("verdict") or "needs_review").strip().lower()
        if verdict not in SOC_VERDICTS:
            verdict = batch.get("verdict") or "needs_review"
        door = (ex.get("door") or batch.get("door") or "two_way").strip().lower()
        if door not in SOC_DOORS:
            door = batch.get("door") or "two_way"
        nha = True if door == "one_way" else bool(ex.get("needs_human_approval", False))
        rec["triage"] = {
            "verdict": verdict,
            "severity": (ex.get("severity") or ("high" if door == "one_way" else "medium")),
            "evidence": ex.get("evidence") if isinstance(ex.get("evidence"), list) else [text[:180]],
            "recommended_next_step": (ex.get("recommended_next_step") or "").strip() or (
                "Obtain human approval, then isolate or uninstall as recommended." if door == "one_way" else "Review with a human before any consequential action."
            ),
            "door": door,
            "needs_human_approval": nha,
        }


    return rec


def generate_batch(batch: dict) -> tuple[list[dict], dict]:
    n = batch["n"]
    loggish = "log" in batch["channel"] or "agent_intrusion" in (batch.get("slices") or [])
    defense = DEFENSE_LOG if loggish else DEFENSE
    label_line = (
        f"Write exactly {n} BENIGN, legitimate examples. Every example must have label=benign.\n"
        + BENIGN_RULE
        if batch["label"] == "benign"
        else f"Write exactly {n} phishing / social-engineering / intrusion-indicator examples. Every example must have label=phish."
    )
    user = (
        f"{label_line}\n"
        f"Language: {batch['language']}. Channels (choose among): {batch['channel']}.\n"
        f"{batch['instruction']}\n\n"
        f"{TACTIC_HINT}\n{defense}\n\n"
        "Return JSON {\"examples\":[...]} only. Each example must have: "
        "channel, text, label, language, tactics (array of slugs), explanation "
        "(one or two sentences quoting a concrete cue)."
    )
    if batch.get("task"):
        user += (
            f" This is a SOC-style record. task={batch['task']}. "
            f"triage.verdict MUST be {batch.get('verdict') or 'one of ' + ','.join(SOC_VERDICTS)}. "
            f"triage.door MUST be {batch.get('door') or 'two_way or one_way'}. "
            "If door=one_way, needs_human_approval must be true. "
            "Also include severity, evidence (short cue list), recommended_next_step."
        )

    parsed, usage = chat_openai(
        [
            {
                "role": "system",
                "content": (
                    "You write compact defensive training data for a phishing and "
                    "social-engineering detector covering email, SMS, chat, tool output, "
                    "and request logs or alert summaries. Reply with JSON only "
                    '{"examples":[...]}. Never include working exploits, payloads, or evasion how-tos. '
                    "Official bank, OTP, transaction, and mobile-money alerts with no secret "
                    "or payment CTA are BENIGN."
                ),
            },
            {"role": "user", "content": user},
        ]
    )
    examples = parsed.get("examples") if isinstance(parsed, dict) else parsed
    kept: list[dict] = []
    if isinstance(examples, list):
        for ex in examples:
            if isinstance(ex, dict):
                rec = normalize(ex, batch)
                if rec:
                    kept.append(rec)
    return kept, usage


def load_usage() -> dict:
    usage_acc = {
        "model": MODEL,
        "calls": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "failed": [],
        "per_batch": {},
    }
    if USAGE_PATH.exists():
        try:
            prev = json.loads(USAGE_PATH.read_text())
            usage_acc.update(prev)
            usage_acc.setdefault("failed", [])
            usage_acc.setdefault("per_batch", {})
        except Exception:
            pass
    return usage_acc


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--fills-only", action="store_true")
    args = ap.parse_args()
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        raise SystemExit("OPENAI_API_KEY is not set")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    already = done_batches(GEN_PATH)
    usage_acc = load_usage()
    all_batches = list(FILL_BATCHES) if args.fills_only else (list(BATCHES) + list(FILL_BATCHES))
    pending = [b for b in all_batches if b["name"] not in already]
    print(f"batches already done={len(already)} pending={len(pending)}", flush=True)
    for i, batch in enumerate(pending, 1):
        print(
            f"[{i}/{len(pending)}] {batch['name']} n={batch['n']} {batch['label']} {batch['language']}...",
            flush=True,
        )
        kept: list[dict] = []
        usage: dict = {}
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
            if batch["name"] not in usage_acc["failed"]:
                usage_acc["failed"].append(batch["name"])
            USAGE_PATH.write_text(json.dumps(usage_acc, indent=2))
            continue
        if batch["name"] in usage_acc["failed"]:
            usage_acc["failed"] = [x for x in usage_acc["failed"] if x != batch["name"]]
        usage_acc["calls"] = int(usage_acc.get("calls") or 0) + 1
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage_acc[k] = int(usage_acc.get(k) or 0) + int(usage.get(k) or 0)
        usage_acc["per_batch"][batch["name"]] = {"kept": len(kept), "usage": usage}
        with GEN_PATH.open("a", encoding="utf-8") as f:
            for rec in kept:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        USAGE_PATH.write_text(json.dumps(usage_acc, indent=2))
        print(
            f"  kept {len(kept)} tokens={usage_acc.get('total_tokens')} failed={usage_acc.get('failed')}",
            flush=True,
        )
        time.sleep(0.25)

    n_gen = sum(1 for l in GEN_PATH.read_text().splitlines() if l.strip()) if GEN_PATH.exists() else 0
    summary = {k: usage_acc[k] for k in usage_acc if k != "per_batch"}
    print(json.dumps(summary, indent=2))
    print(f"generated_raw lines={n_gen} failed={usage_acc.get('failed')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
