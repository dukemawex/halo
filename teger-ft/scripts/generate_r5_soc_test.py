#!/usr/bin/env python3
"""Generate held-out soc_agentic TEST gold with Gemini 2.5 Pro via OpenRouter.

Different family from R5 train (Claude Sonnet 4.5). Defensive data only.

Resumable: completed batch names in generated_raw.jsonl are skipped.
Never prints API keys. Defensive training data only.
"""
from __future__ import annotations

import argparse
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
from r5_soc_test_batches import BATCHES, DEFENSE, LABEL_RULE, TACTIC_HINT, counts  # noqa: E402
from taxonomy import TACTICS_ALL, NONE_TACTIC, SOC_TASKS, SOC_DOORS, SOC_SEVERITY, SOURCE_TYPES  # noqa: E402

OUT_DIR = ROOT / "data" / "r5_soc"
GEN_PATH = OUT_DIR / "test_generated_raw.jsonl"
USAGE_PATH = ROOT / "reports" / "r5_soc_test_usage.json"
STATE_PATH = OUT_DIR / "TEST_RESUME_STATE.md"
MODEL = "mistralai/mistral-large-4-1t-a52b"
ALLOWED = set(TACTICS_ALL) | {NONE_TACTIC, "unknown"}
ALLOWED_CHANNELS = set(SOURCE_TYPES)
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




def chat_openai(messages: list[dict], temperature: float = 0.8, max_tokens: int = 12000) -> tuple[dict, dict]:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set")
    body = {"model": MODEL, "messages": messages, "response_format": {"type": "json_object"}}
    if MODEL.startswith("gpt-5") or MODEL.startswith("o"):
        body["max_completion_tokens"] = max_tokens
        if temperature is not None:
            body["temperature"] = temperature
    else:
        body["max_tokens"] = max_tokens
        body["temperature"] = temperature
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=240) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"OpenAI HTTP {e.code}: {err}") from None
    content = (payload.get("choices") or [{}])[0].get("message", {}).get("content") or ""
    return extract_json(content), payload.get("usage") or {}


def chat_nvidia(messages: list[dict], temperature: float = 0.8, max_tokens: int = 16000) -> tuple[dict, dict]:
    """NVIDIA Integrate API (OpenAI-compatible). Used for the held-out test set."""
    key = os.environ.get("NVIDIA_API_KEY", "").strip()
    if not key:
        raise SystemExit("NVIDIA_API_KEY is not set")
    body = {
        "model": MODEL,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": messages,
    }
    req = urllib.request.Request(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"NVIDIA HTTP {e.code}: {err}") from None
    msg = (payload.get("choices") or [{}])[0].get("message", {}) or {}
    content = msg.get("content") or ""
    return extract_json(content), payload.get("usage") or {}


def chat_openrouter(messages: list[dict], temperature: float = 0.8, max_tokens: int = 12000) -> tuple[dict, dict]:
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
            "X-Title": "Teger Halo r5 soc_agentic test",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=240) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"OpenRouter HTTP {e.code}: {err}") from None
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


def add_usage(usage: dict) -> None:
    USAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
    prev = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": MODEL}
    if USAGE_PATH.exists():
        try:
            prev.update(json.loads(USAGE_PATH.read_text()))
        except Exception:
            pass
    prev["calls"] = int(prev.get("calls") or 0) + 1
    prev["prompt_tokens"] = int(prev.get("prompt_tokens") or 0) + int(usage.get("prompt_tokens") or 0)
    prev["completion_tokens"] = int(prev.get("completion_tokens") or 0) + int(usage.get("completion_tokens") or 0)
    prev["total_tokens"] = int(prev.get("total_tokens") or 0) + int(usage.get("total_tokens") or (usage.get("prompt_tokens") or 0) + (usage.get("completion_tokens") or 0))
    USAGE_PATH.write_text(json.dumps(prev, indent=2))


def write_state(msg: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    done = sorted(done_batches(GEN_PATH))
    n_lines = 0
    if GEN_PATH.exists():
        n_lines = sum(1 for l in GEN_PATH.read_text().splitlines() if l.strip())
    text = (
        f"# R5 SOC resume state\n\n"
        f"- Updated: {time.strftime('%Y-%m-%d %H:%M WAT')}\n"
        f"- Test generator: {MODEL} (held-out, different family from train)\n"
        f"- Batches done: {len(done)} / {len(BATCHES)}\n"
        f"- Raw lines: {n_lines}\n"
        f"- Last: {msg}\n"
        f"- Usage: {USAGE_PATH}\n"
        f"- Continue from R3 ckpt-258 (R4 did not switch).\n"
        f"- Do not launch Modal train until gold is packed and deduped.\n"
    )
    STATE_PATH.write_text(text)


def normalize(ex: dict, batch: dict) -> dict | None:
    text = WS.sub(" ", (ex.get("text") or "").strip())
    if len(text) < 40:
        return None
    label = (ex.get("label") or batch["label"]).strip().lower()
    if label in {"spam", "smishing", "scam", "fraud", "true_positive", "actionable", "finding"}:
        label = "phish"
    if label in {"ham", "legit", "legitimate", "ok", "approved", "healthy", "false_positive"}:
        label = "benign"
    if label not in {"phish", "benign"}:
        return None
    label = batch["label"]
    channel = (ex.get("channel") or batch["channel"].split(",")[0]).strip().lower()
    if channel not in ALLOWED_CHANNELS:
        channel = batch["channel"].split(",")[0].strip()
    tactics = ex.get("tactics") or []
    if isinstance(tactics, str):
        tactics = [tactics]
    tactics = [t.strip() for t in tactics if isinstance(t, str) and t.strip() in ALLOWED]
    if label == "benign":
        tactics = [NONE_TACTIC]
    elif not tactics:
        default = {
            "detection_triage": "pretexting",
            "security_health": "coverage_gap",
            "patch_planning": "unpatched_exposure",
            "asset_owner_discovery": "unmanaged_asset",
            "shadow_remote_access": "unsanctioned_remote_access",
            "ai_usage": "unsanctioned_ai_usage",
        }.get(batch["task"], "pretexting")
        tactics = [default]
    if label == "phish" and tactics == [NONE_TACTIC]:
        tactics = [{
            "detection_triage": "pretexting",
            "security_health": "coverage_gap",
            "patch_planning": "unpatched_exposure",
            "asset_owner_discovery": "unmanaged_asset",
            "shadow_remote_access": "unsanctioned_remote_access",
            "ai_usage": "unsanctioned_ai_usage",
        }.get(batch["task"], "pretexting")]
    explanation = WS.sub(" ", (ex.get("explanation") or "").strip())
    if len(explanation) < 20:
        explanation = (
            "Cue: the record is approved, healthy, or a documented false positive."
            if label == "benign"
            else "Cue: the record shows an actionable unsanctioned risk or true-positive finding."
        )
    if len(explanation) > 400:
        explanation = explanation[:397].rsplit(" ", 1)[0] + "."
    lang = (ex.get("language") or batch["language"].split(",")[0]).strip().lower()
    if lang not in {"en", "fr", "es", "ar", "ig", "sw", "pcm", "pt", "yo", "ha"}:
        lang = batch["language"].split(",")[0].strip()
    task = (ex.get("task") or batch["task"]).strip().lower()
    if task not in SOC_TASKS:
        task = batch["task"]
    triage = ex.get("triage") if isinstance(ex.get("triage"), dict) else {}
    verdict = WS.sub(" ", str(triage.get("verdict") or ex.get("verdict") or "")).strip()
    if not verdict:
        verdict = "true_positive" if label == "phish" else "approved"
    severity = str(triage.get("severity") or ex.get("severity") or "").strip().lower()
    if severity not in SOC_SEVERITY:
        severity = "high" if label == "phish" else "low"
    evidence = triage.get("evidence") or ex.get("evidence") or []
    if isinstance(evidence, str):
        evidence = [evidence]
    evidence = [WS.sub(" ", str(e)).strip() for e in evidence if str(e).strip()][:6]
    if not evidence:
        evidence = [text[:160]]
    next_step = WS.sub(" ", str(triage.get("recommended_next_step") or ex.get("recommended_next_step") or "")).strip()
    if not next_step:
        next_step = (
            "Recommend a human review of the evidence before any change."
            if label == "phish"
            else "No change recommended; record as approved or healthy."
        )
    door = str(triage.get("door") or ex.get("door") or "two_way").strip().lower()
    if door not in SOC_DOORS:
        door = "two_way"
    nha = triage.get("needs_human_approval")
    if not isinstance(nha, bool):
        nha = door == "one_way"
    if door == "one_way":
        nha = True
    return {
        "batch": batch["name"],
        "source": f"openrouter-synthetic:{MODEL}:r5_soc:{batch['name']}",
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
        "task": task,
        "triage": {
            "verdict": verdict,
            "severity": severity,
            "evidence": evidence,
            "recommended_next_step": next_step[:400],
            "door": door,
            "needs_human_approval": nha,
        },
        "label_source": "gemini_2_5_pro_synthetic_unverified",
        "year_era": "2024-2026",
    }


def chat(messages: list[dict], temperature: float = 0.8, max_tokens: int = 16000) -> tuple[dict, dict]:
    if BACKEND == "nvidia":
        return chat_nvidia(messages, temperature=temperature, max_tokens=max_tokens)
    if BACKEND == "openai":
        return chat_openai(messages, temperature=temperature, max_tokens=max_tokens)
    return chat_openrouter(messages, temperature=temperature, max_tokens=max_tokens)


BACKEND = "nvidia"


def generate_batch(batch: dict) -> tuple[list[dict], dict]:
    n = batch["n"]
    label_line = (
        f"Write exactly {n} BENIGN examples. Every example must have label=benign. "
        "These are look-alikes: approved RMM, sanctioned AI, healthy assets, "
        "documented false-positive detections, already-patched or excepted CVEs, "
        "or records with insufficient owner evidence.\n"
        if batch["label"] == "benign"
        else f"Write exactly {n} actionable-finding examples. Every example must have label=phish.\n"
    )
    user = (
        f"{label_line}"
        f"Task: {batch['task']}. Language: {batch['language']}. "
        f"Channels (choose among): {batch['channel']}.\n"
        f"{batch['instruction']}\n\n"
        f"{LABEL_RULE}\n{TACTIC_HINT}\n{DEFENSE}\n\n"
        "Return JSON {\"examples\":[...]} only. Each example must have: "
        "channel, text (the alert, inventory snippet, usage log, email, SMS, chat, or log), "
        "label, language, task, tactics (array of slugs), explanation "
        "(one or two sentences quoting a concrete cue), and triage "
        "{verdict, severity, evidence, recommended_next_step, door, needs_human_approval}."
    )
    parsed, usage = chat(
        [
            {
                "role": "system",
                "content": (
                    "You write compact defensive training data for Teger, a phishing "
                    "and social-engineering detector that also performs vendor-neutral "
                    "SOC analysis (detection triage, security health, patch planning, "
                    "asset-owner inference, shadow remote-access hunting, and AI-usage "
                    "governance). Reply with JSON only {\"examples\":[...]}. "
                    "Never include working exploits, payloads, or evasion how-tos. "
                    "Approved, healthy, sanctioned, or documented-false-positive records are BENIGN. "
                    "Prefer door=two_way. one_way actions always need_human_approval=true."
                ),
            },
            {"role": "user", "content": user},
        ]
    )
    examples = parsed.get("examples") if isinstance(parsed, dict) else None
    if not isinstance(examples, list):
        raise ValueError("no examples list in model output")
    out = []
    for ex in examples:
        if isinstance(ex, dict):
            rec = normalize(ex, batch)
            if rec:
                out.append(rec)
    return out, usage


def append_rows(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main() -> int:
    global MODEL, BACKEND
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="comma-separated batch name substrings")
    ap.add_argument("--limit-batches", type=int, default=0)
    ap.add_argument("--backend", default="nvidia", choices=("nvidia", "openai", "openrouter"))
    ap.add_argument("--model", default="", help="Override model id")
    args = ap.parse_args()
    BACKEND = args.backend
    if args.model:
        MODEL = args.model
    elif BACKEND == "nvidia":
        MODEL = "mistralai/mistral-large-4-1t-a52b"
    elif BACKEND == "openai":
        MODEL = "gpt-5.1"
    if BACKEND == "openrouter" and not os.environ.get("OPENROUTER_API_KEY", "").strip():
        raise SystemExit("OPENROUTER_API_KEY is not set")
    if BACKEND == "openai" and not os.environ.get("OPENAI_API_KEY", "").strip():
        raise SystemExit("OPENAI_API_KEY is not set")
    if BACKEND == "nvidia" and not os.environ.get("NVIDIA_API_KEY", "").strip():
        raise SystemExit("NVIDIA_API_KEY is not set")
    wanted = [s.strip() for s in args.only.split(",") if s.strip()]
    batches = BATCHES
    if wanted:
        batches = [b for b in BATCHES if any(w in b["name"] for w in wanted)]
    done = done_batches(GEN_PATH)
    todo = [b for b in batches if b["name"] not in done]
    if args.limit_batches:
        todo = todo[: args.limit_batches]
    print(json.dumps({"requested": counts(), "already_done": len(done), "todo": [b["name"] for b in todo]}, indent=2))
    write_state(f"starting {len(todo)} batches")
    failures = []
    for i, batch in enumerate(todo, 1):
        for attempt in range(1, 4):
            try:
                rows, usage = generate_batch(batch)
                add_usage(usage)
                if len(rows) < max(1, int(batch["n"] * 0.5)):
                    raise ValueError(f"too few kept rows {len(rows)}/{batch['n']}")
                append_rows(GEN_PATH, rows)
                msg = f"OK {batch['name']} {len(rows)}/{batch['n']} attempt {attempt}"
                print(msg, flush=True)
                write_state(msg)
                break
            except Exception as e:
                msg = f"FAIL {batch['name']} attempt {attempt}: {type(e).__name__}: {e}"
                print(msg, flush=True)
                write_state(msg)
                if attempt == 3:
                    failures.append({"batch": batch["name"], "error": str(e)[:300]})
                else:
                    time.sleep(4 * attempt)
    print(json.dumps({"failures": failures, "done": sorted(done_batches(GEN_PATH))}, indent=2))
    write_state("generator pass finished; failures=" + str(len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
