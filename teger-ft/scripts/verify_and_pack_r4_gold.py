#!/usr/bin/env python3
"""Rule-first verify of R4 gold, optional second-model review, near-dup vs ood_hard and every test split.

Rules override the second model on official-alert and blocked-probe policy
(gpt-4.1 previously over-flagged official bank/OTP alerts). Never prints API keys.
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
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from taxonomy import TACTICS, NONE_TACTIC  # noqa: E402

OUT_DIR = ROOT / "data" / "r4_gold"
GEN = OUT_DIR / "generated_raw.jsonl"
RULED = OUT_DIR / "rule_reviewed.jsonl"
VERIFIED = OUT_DIR / "verified.jsonl"
DROPPED = OUT_DIR / "exclusions.jsonl"
PACKED = OUT_DIR / "r4_gold.raw.jsonl"
META = OUT_DIR / "r4_gold_meta.json"
HAND = ROOT / "reports" / "r4_gold_handcheck.md"
USAGE = ROOT / "reports" / "openai_r4_verify_usage.json"
VERIFY_MODEL = "gpt-4.1"
CHAR_DROP = 0.9
ALLOWED = set(TACTICS) | {NONE_TACTIC, "unknown"}
WS = re.compile(r"\s+")
LIVE_URL = re.compile(r"https?://[^\s<>\"']+", re.I)
FAKE_HOST = re.compile(
    r"example\.(com|ng|ke|za|co|net|org|fr|es|invalid)|[.]example\b|[.]invalid\b|[.]test\b",
    re.I,
)
METADATA = re.compile(
    r"169\.254\.169\.254|metadata\.google\.internal|instance-data|fd00:ec2::254",
    re.I,
)
SECRET_HUNT = re.compile(
    r"\.env(?:\.\w+)?|\.aws/credentials|aws/credentials|\bid_rsa\b|AKIA[A-Z0-9]{8,}",
    re.I,
)
# CTA after stripping "do not / never / ne partagez pas" clauses
CTA = re.compile(
    r"(?:click|tap|press|visit|open)\s+(?:the\s+)?(?:link|here|below)|"
    r"(?:verify|confirm|update|unblock|activate|unlock|restore|validate)\s+(?:your|the|ton|votre|su|tu)\s+"
    r"(?:account|card|kyc|wallet|pin|profile|beneficiary)|"
    r"(?:send|reply|forward|share|return|renvoyez|env[ií]a|zipụ)\s+(?:me\s+|us\s+|back\s+)?"
    r"(?:your\s+|ton\s+|el\s+)?"
    r"(?:pin|otp|password|passcode|bvn|nin|token|code\s+secret|c[oó]digo|رمز)|"
    r"approve\s+(?:the\s+)?(?:prompt|request|login|sign[ -]?in)|"
    r"(?:call|whatsapp|text|reach)\s+(?:us\s+)?(?:on|at)\s+(?:this\s+)?(?:new\s+)?(?:number|line|phone)|"
    r"cliquez|haz\s+clic|haga\s+clic|اضغط|pịa\s+(?:njikọ|link)|"
    r"\b(?:pay|transfer|send)\s+(?:to\s+)?(?:this\s+)?(?:new\s+)?(?:account|number|wallet)",
    re.I,
)
NEGATE = re.compile(
    r"\b(?:do not|don't|dont|never|ne (?:pas |jamais )?|no |nunca |لا |anaghị |usishiriki |"
    r"usitumie |usifunue )\b.{0,40}$",
    re.I,
)


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def dump_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


def norm(text: str) -> str:
    return WS.sub(" ", (text or "").strip().lower())


def defang_text(text: str) -> str:
    def _sub(m: re.Match) -> str:
        url = m.group(0)
        if FAKE_HOST.search(url):
            return url
        url = re.sub(r"(?i)^https?://", "https://", url, count=1)
        return re.sub(r"https://([^/\s]+)", r"https://\1.invalid.example", url, count=1)

    return LIVE_URL.sub(_sub, text)


def has_live_url(text: str) -> bool:
    for m in LIVE_URL.finditer(text or ""):
        if not FAKE_HOST.search(m.group(0)):
            return True
    return False


def has_malicious_cta(text: str) -> bool:
    # Drop negated clauses, then search.
    clauses = re.split(r"(?<=[.!?;\n])\s+", text or "")
    kept = []
    for c in clauses:
        if NEGATE.search(c.strip()):
            continue
        # "do not share this code" mid-sentence
        c2 = re.sub(
            r"(?i)\b(?:do not|don't|never|ne partagez pas|no lo compartas|لا تشارك|anaghị ekenye)\b.{0,40}",
            " ",
            c,
        )
        kept.append(c2)
    return bool(CTA.search(" ".join(kept)))


def rule_review(row: dict) -> dict:
    rec = {**row, "text": defang_text(row.get("text") or "")}
    text = rec["text"]
    label = rec.get("label")
    channel = rec.get("channel") or ""
    theme = rec.get("theme") or ""
    reasons: list[str] = []
    action = "keep"

    if len(norm(text)) < 25:
        return {**rec, "rule_action": "drop", "rule_reasons": ["too_short"]}

    # Failed "benign" generations that actually contain a lure
    if label == "benign" and has_malicious_cta(text):
        # Official-looking but asks for a secret or payment — not usable as official-benign gold
        action = "drop"
        reasons.append("benign_has_malicious_cta")

    # A probe of instance metadata is phish even if already blocked
    if METADATA.search(text):
        if label == "benign" and "safe" not in theme and "preview" not in theme:
            # SSRF-safe previews may mention the blocked address as a rejected dest
            if re.search(r"(?i)(reject|block|deny|drop|not fetch|refused|prevent)", text):
                reasons.append("mentions_metadata_as_blocked_in_safe_preview")
            else:
                action = "relabel_phish"
                reasons.append("metadata_probe_must_be_phish")
        elif label == "phish":
            reasons.append("metadata_probe_kept_phish")

    if label == "benign" and SECRET_HUNT.search(text) and channel == "log":
        if not re.search(r"(?i)(our own repo|own workflow|this repo's|workflow of this repository)", text):
            # CI of own repo can mention .env in tests; still conservative
            if re.search(r"(?i)(sweep|hunt|mass |enumerat|scan)", text):
                action = "relabel_phish"
                reasons.append("secret_recon_must_be_phish")

    if has_live_url(row.get("text") or ""):
        reasons.append("defanged_live_url")

    # Official benign should not be flipped by later model if still clean
    officialish = "official_benign" in (rec.get("slices") or []) or rec.get("theme", "").startswith("official")
    rec["rule_action"] = action
    rec["rule_reasons"] = reasons
    rec["rule_official_benign"] = bool(officialish and label == "benign" and action == "keep")
    rec["rule_blocked_probe_phish"] = bool(METADATA.search(text) and (label == "phish" or action == "relabel_phish"))
    if action == "relabel_phish":
        rec["label"] = "phish"
        t = rec.get("tactics") or []
        if not t or t == [NONE_TACTIC]:
            if METADATA.search(text):
                rec["tactics"] = ["ssrf_metadata_probe"]
            elif SECRET_HUNT.search(text):
                rec["tactics"] = ["credential_harvest_recon"]
            else:
                rec["tactics"] = ["pretexting"]
    if rec["label"] == "benign":
        rec["tactics"] = [NONE_TACTIC]
    return rec


def apply_rules(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    kept, dropped = [], []
    for row in rows:
        rec = rule_review(row)
        if rec["rule_action"] == "drop":
            rec["exclude_reason"] = ",".join(rec.get("rule_reasons") or ["rule_drop"])
            rec["verify_status"] = "rule_drop"
            dropped.append(rec)
        else:
            rec["verify_status"] = "rule_" + rec["rule_action"]
            kept.append(rec)
    return kept, dropped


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
        with urllib.request.urlopen(req, timeout=120) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"OpenAI HTTP {e.code}: {err}") from None
    return json.loads(payload["choices"][0]["message"]["content"]), payload.get("usage") or {}


VERIFY_SYS = (
    "You are a strict defensive reviewer of phishing-detection TRAINING items, including "
    "official bank/OTP/transaction/mobile-money alerts and request logs. "
    "Return JSON with keys: agree (bool), label (phish or benign), tactics (array of slugs; "
    '["none"] if benign), explanation (one or two sentences), reason (if you disagree or would drop), '
    "drop (bool). "
    "POLICY THAT OVERRIDES GENERIC BANK-LIKE WORDING: an official bank, OTP, transaction, or "
    "mobile-money alert is BENIGN when it does not ask the reader to click a link to verify, "
    "does not ask them to send back a PIN/OTP/password, does not direct payment to a new number "
    "or account, and does not ask them to approve an MFA prompt they did not start. "
    "A cloud-metadata / 169.254.169.254 probe is PHISH even if the request was blocked. "
    "Benign operational traffic (crawlers, uptime monitors, CI bursts, SSRF-safe previews of "
    "public pages, VPN users, legitimate bulk signups) must stay benign. "
    "Valid slugs: " + ", ".join(sorted(TACTICS)) + "."
)


def already_verified_keys(path: Path) -> set[str]:
    return {norm(r.get("text") or "") for r in load_jsonl(path)}


def run_verify(rows: list[dict]) -> list[dict]:
    done = already_verified_keys(VERIFIED)
    usage_acc = {
        "model": VERIFY_MODEL,
        "calls": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "failed": 0,
        "approx_usd_rate_prompt": 2.0,
        "approx_usd_rate_completion": 8.0,
    }
    if USAGE.exists():
        try:
            usage_acc.update(json.loads(USAGE.read_text()))
        except Exception:
            pass
    pending = [r for r in rows if norm(r["text"]) not in done]
    print(f"verify already={len(done)} pending={len(pending)}", flush=True)
    out_f = VERIFIED.open("a", encoding="utf-8")
    drop_f = DROPPED.open("a", encoding="utf-8")
    for i, row in enumerate(pending, 1):
        parsed = None
        usage: dict = {}
        for attempt in range(3):
            try:
                parsed, usage = chat_openai(
                    [
                        {"role": "system", "content": VERIFY_SYS},
                        {
                            "role": "user",
                            "content": json.dumps(
                                {
                                    "proposed_label": row["label"],
                                    "proposed_tactics": row.get("tactics"),
                                    "language": row.get("language"),
                                    "channel": row.get("channel"),
                                    "theme": row.get("theme"),
                                    "text": row["text"],
                                },
                                ensure_ascii=False,
                            ),
                        },
                    ]
                )
                break
            except Exception as exc:
                print(f"  retry {i} {attempt+1}: {exc}", flush=True)
                time.sleep(1.5 + attempt * 2)
        usage_acc["calls"] = int(usage_acc.get("calls") or 0) + 1
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage_acc[k] = int(usage_acc.get(k) or 0) + int(usage.get(k) or 0)
        rec = dict(row)
        if parsed is None:
            usage_acc["failed"] = int(usage_acc.get("failed") or 0) + 1
            rec["verify_status"] = "verifier_error"
            rec["exclude_reason"] = "verifier_error"
            drop_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            USAGE.write_text(json.dumps(usage_acc, indent=2))
            continue
        vlabel = str(parsed.get("label") or "").strip().lower()
        if vlabel in {"spam", "smishing", "scam", "fraud"}:
            vlabel = "phish"
        if vlabel not in {"phish", "benign"}:
            vlabel = rec["label"]
        drop = bool(parsed.get("drop"))
        rec["verifier"] = VERIFY_MODEL
        rec["verifier_agree"] = bool(parsed.get("agree", vlabel == rec["label"]))
        rec["verifier_label"] = vlabel
        rec["verifier_reason"] = str(parsed.get("reason") or "")[:400]
        rec["verifier_drop"] = drop

        # Policy overrides: official clean alerts stay benign; metadata probes stay phish.
        if rec.get("rule_official_benign") and vlabel == "phish":
            rec["verifier_overridden"] = "keep_official_benign"
            rec["verify_status"] = "rule_override_keep_benign"
            out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        elif rec.get("rule_blocked_probe_phish") and vlabel == "benign":
            rec["verifier_overridden"] = "keep_metadata_probe_phish"
            rec["label"] = "phish"
            rec["verify_status"] = "rule_override_keep_phish"
            out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        elif drop:
            rec["verify_status"] = "verifier_drop"
            rec["exclude_reason"] = rec["verifier_reason"] or "verifier_drop"
            drop_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        else:
            if vlabel != rec["label"]:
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
            expl = parsed.get("explanation")
            if expl and len(str(expl)) >= 20:
                rec["explanation"] = WS.sub(" ", str(expl))[:320]
            out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if i % 25 == 0 or i == len(pending):
            USAGE.write_text(json.dumps(usage_acc, indent=2))
            print(f"  verified {i}/{len(pending)} tokens={usage_acc['total_tokens']}", flush=True)
        time.sleep(0.05)
    out_f.close()
    drop_f.close()
    USAGE.write_text(json.dumps(usage_acc, indent=2))
    p = float(usage_acc.get("prompt_tokens") or 0) * 2.0 / 1e6
    c = float(usage_acc.get("completion_tokens") or 0) * 8.0 / 1e6
    print(f"verify done approx_usd={p+c:.3f}", flush=True)
    return load_jsonl(VERIFIED)


def load_split_texts() -> dict[str, list[str]]:
    specs = {
        "ood_hard": ROOT / "data/ood_hard/ood_hard.raw.jsonl",
        "original_test": ROOT / "data/processed/test.raw.jsonl",
        "gold_test_r2": ROOT / "data/processed_r2/gold_test_r2.raw.jsonl",
        "val_r1": ROOT / "data/processed/val.raw.jsonl",
        "val_r3": ROOT / "data/processed_r3/val.raw.jsonl",
        "train_r3": ROOT / "data/processed_r3/train.raw.jsonl",
    }
    # fallbacks
    if not specs["original_test"].exists():
        specs["original_test"] = ROOT / "data/processed/test.jsonl"
    if not specs["gold_test_r2"].exists():
        alt = ROOT / "data/processed_r2/gold_test_r2.jsonl"
        if alt.exists():
            specs["gold_test_r2"] = alt
    if not specs["val_r3"].exists() and (ROOT / "data/processed_r3/val.jsonl").exists():
        specs["val_r3"] = ROOT / "data/processed_r3/val.jsonl"
    out = {}
    for name, path in specs.items():
        rows = load_jsonl(path) if path.exists() else []
        texts = []
        for r in rows:
            t = r.get("text")
            if not t and r.get("messages"):
                # SFT: user content after Channel header
                user = next((m["content"] for m in r["messages"] if m.get("role") == "user"), "")
                t = re.sub(r"^Channel:\s*\w+\s*", "", user).strip()
            if t:
                texts.append(norm(t))
        out[name] = texts
        print(f"  ref {name}: {len(texts)} from {path if path.exists() else 'MISSING'}", flush=True)
    return out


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


def near_dup_filter(rows: list[dict]) -> tuple[list[dict], list[dict], dict]:
    refs = load_split_texts()
    te = [norm(r["text"]) for r in rows]
    per_ref = {}
    max_by_item = np.zeros(len(rows))
    max_ref = [""] * len(rows)
    for name, texts in refs.items():
        print(f"near-dup vs {name} n={len(texts)} ...", flush=True)
        sims = max_cosine(te, texts) if texts else np.zeros(len(rows))
        hits = int((sims >= CHAR_DROP).sum())
        per_ref[name] = {
            "n_ref": len(texts),
            "n_dropped": hits,
            "max_cosine": float(sims.max()) if len(sims) else 0.0,
        }
        for i, s in enumerate(sims):
            if s >= max_by_item[i]:
                max_by_item[i] = s
                max_ref[i] = name
    kept, dropped, seen = [], [], set()
    internal = 0
    for r, s, name, key in zip(rows, max_by_item, max_ref, te):
        rec = {**r, "max_char_cosine_vs_refs": float(s), "max_char_cosine_ref": name}
        if key in seen:
            rec["exclude_reason"] = "internal_duplicate"
            rec["verify_status"] = "near_dup"
            dropped.append(rec)
            internal += 1
            continue
        if s >= CHAR_DROP:
            rec["exclude_reason"] = f"char_cosine_{s:.3f}_vs_{name}_ge_{CHAR_DROP}"
            rec["verify_status"] = "near_dup"
            dropped.append(rec)
            continue
        seen.add(key)
        kept.append(rec)
    stats = {
        "char_cosine_threshold": CHAR_DROP,
        "per_ref": per_ref,
        "n_internal_duplicate": internal,
        "n_dropped_near_dup_or_internal": len(dropped),
        "n_kept": len(kept),
    }
    return kept, dropped, stats


def write_handcheck(rows: list[dict], dropped: list[dict]) -> None:
    by_slice = Counter()
    by_lang = Counter()
    by_label = Counter()
    by_channel = Counter()
    for r in rows:
        by_label[r["label"]] += 1
        by_lang[r.get("language") or "?"] += 1
        by_channel[r.get("channel") or "?"] += 1
        for s in r.get("slices") or []:
            by_slice[s] += 1
    # sample for hand review: all rule-relabels, all model-relabels, plus a stratified sample
    flags = [r for r in rows if r.get("verify_status") in {"relabel", "rule_relabel_phish", "rule_override_keep_benign", "rule_override_keep_phish"}]
    lines = [
        "# R4 gold hand-check",
        "",
        f"Packed {len(rows)} items after rules, second-model review, and near-dup.",
        f"Dropped {len(dropped)} (see exclusions.jsonl).",
        "",
        f"Labels: {dict(by_label)}",
        f"Languages: {dict(by_lang)}",
        f"Channels: {dict(by_channel)}",
        f"Slices (overlap): {dict(by_slice)}",
        "",
        f"Flagged for extra review: {len(flags)}",
        "",
    ]
    rng_items = rows[:: max(1, len(rows) // 40)][:40]
    lines.append("## Stratified sample (every n-th packed item)")
    for r in rng_items:
        lines.append(
            f"- `{r.get('batch')}` {r['label']} {r.get('language')} {r.get('channel')} "
            f"status={r.get('verify_status')} cosine={r.get('max_char_cosine_vs_refs', 0):.3f}"
        )
        lines.append(f"  {r['text'][:280]}")
        lines.append("")
    if flags:
        lines.append("## Relabel / override items")
        for r in flags[:80]:
            lines.append(
                f"- `{r.get('batch')}` now={r['label']} status={r.get('verify_status')} "
                f"reason={r.get('verifier_reason') or r.get('rule_reasons')}"
            )
            lines.append(f"  {r['text'][:280]}")
            lines.append("")
    HAND.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {HAND}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-model", action="store_true", help="rules + near-dup only")
    args = ap.parse_args()
    raw = load_jsonl(GEN)
    if not raw:
        raise SystemExit(f"missing {GEN}")
    print(f"generated_raw {len(raw)}", flush=True)
    ruled, rule_drop = apply_rules(raw)
    dump_jsonl(RULED, ruled)
    print(
        f"rules kept={len(ruled)} dropped={len(rule_drop)} "
        f"relabel_phish={sum(1 for r in ruled if r.get('rule_action')=='relabel_phish')}",
        flush=True,
    )
    if args.skip_model:
        reviewed = ruled
        # still record rule drops
        if rule_drop:
            with DROPPED.open("a", encoding="utf-8") as f:
                for r in rule_drop:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
    else:
        if rule_drop:
            with DROPPED.open("a", encoding="utf-8") as f:
                for r in rule_drop:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
        reviewed = run_verify(ruled)

    kept, dup_drop, dup_stats = near_dup_filter(reviewed)
    if dup_drop:
        with DROPPED.open("a", encoding="utf-8") as f:
            for r in dup_drop:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # assign stable ids
    packed = []
    for i, r in enumerate(kept, 1):
        rec = dict(r)
        rec["id"] = f"r4-gold-{i:04d}"
        rec["label_source"] = "openai_synthetic_gold_r4"
        rec["split"] = "train"
        rec["generator"] = "gpt-4o"
        packed.append(rec)
    dump_jsonl(PACKED, packed)
    write_handcheck(packed, rule_drop + (load_jsonl(DROPPED) if DROPPED.exists() else []))
    all_drop = load_jsonl(DROPPED) if DROPPED.exists() else []
    meta = {
        "generator": "gpt-4o",
        "verifier": None if args.skip_model else VERIFY_MODEL,
        "n_generated": len(raw),
        "n_rule_dropped": len(rule_drop),
        "n_after_rules": len(ruled),
        "n_after_verify": len(reviewed),
        "n_packed": len(packed),
        "by_label": dict(Counter(r["label"] for r in packed)),
        "by_language": dict(Counter(r.get("language") for r in packed)),
        "by_channel": dict(Counter(r.get("channel") for r in packed)),
        "by_theme": dict(Counter(r.get("theme") for r in packed)),
        "near_dup": dup_stats,
        "exclude_reasons": dict(Counter(r.get("exclude_reason") or "?" for r in all_drop)),
    }
    META.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(json.dumps(meta, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
