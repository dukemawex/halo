#!/usr/bin/env python3
"""Drop off-theme bank/SMS items from R4 log batches and emit fill-batch specs.

Resumable: rewrites generated_raw.jsonl in place after backing up, and writes
fill batch names that generate_r4_gold.py can run (BATCHES is extended at import
if r4_gold_fill_batches is present).
"""
from __future__ import annotations

import json
import re
import shutil
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "data" / "r4_gold" / "generated_raw.jsonl"
BACKUP = ROOT / "data" / "r4_gold" / "generated_raw.pre_log_cleanup.jsonl"
DROPPED = ROOT / "data" / "r4_gold" / "theme_mismatch_exclusions.jsonl"
FILL_SPEC = ROOT / "scripts" / "r4_gold_fill_batches.py"

# Strong "this is actually a request log / SOC trace" cues
LOGISH = re.compile(
    r"(?i)("
    r"HTTP/|GET |POST |HEAD |PUT |WAF|user-agent|user_agent|"
    r"\b(?:192\.0\.2|198\.51\.100|203\.0\.113)\.\d+\b|2001:db8|169\.254\.169\.254|"
    r"Googlebot|Bingbot|ResearchCrawler|/health|/ping|/robots\.txt|"
    r"\.env(?:\.\w+)?|\.aws/credentials|ssrf|link[- ]preview|"
    r"CI/CD|github.actions|runner|workflow|"
    r"disposable email|throwaway|proxy (?:cycl|hop|rotat)|callback host|"
    r"mass clones|secret mining|OAuth token|instance metadata|"
    r"autonomous agent|agent initiated|process log|SOC |"
    r"-\s-\s\[|/latest/meta-data/"
    r")"
)
# Bank/wallet SMS that wandered into a log batch
BANK_SMS = re.compile(
    r"(?i)("
    r"\b(?:GTBank|Access Bank|Zenith Bank|UBA|First Bank|Equity Bank|KCB|"
    r"Safaricom|M-Pesa|MoMo|OPay|PalmPay|Wave|Orange Money)\b.{0,80}"
    r"(?:credited|debited|received|OTP|balance|transaction|wallet|transfer)"
    r"|Credit Alert:|Transaction Alert|"
    r"Your (?:OTP|account|wallet|loan)|"
    r"Dear Customer,"
    r")"
)
# Generic email/SMS phish that is not a log about an intrusion
GENERIC_PHISH = re.compile(
    r"(?i)("
    r"flagged with subject|email flagged|customer reported receiving|"
    r"user received (?:a )?(?:message|call|email)|"
    r"phishing SMS detected|Email with attachment|"
    r"WhatsApp message claiming|posing as IT support to extract"
    r")"
)

KEEP_EVEN_IF_OTHER = {
    # narrative SOC still on-theme for these phish log batches
    "r4_log_harness": re.compile(
        r"(?i)(agent|credential|recon|login attempt|API requests|unauthorized access|harvest)"
    ),
    "r4_log_sybil": re.compile(
        r"(?i)(disposable|throwaway|proxy|callback host|multiple IPs|cluster|rate limit)"
    ),
    "r4_log_cred_mine": re.compile(
        r"(?i)(clone|secret min|OAuth|private key|deleted git|\.env|package|SSH login|"
        r"failed login attempts from IP)"
    ),
    "r4_log_cred_sweep": re.compile(
        r"(?i)(\.env|\.aws/credentials|metadata|route sweep|failed login|"
        r"tool-like|user-agent|DNS queries)"
    ),
}


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def keep_log_item(row: dict) -> bool:
    text = row.get("text") or ""
    batch = row.get("batch") or ""
    if not batch.startswith("r4_log"):
        return True
    if BANK_SMS.search(text) and not LOGISH.search(text):
        return False
    if LOGISH.search(text):
        return True
    pat = KEEP_EVEN_IF_OTHER.get(batch)
    if pat and pat.search(text) and not GENERIC_PHISH.search(text):
        return True
    if GENERIC_PHISH.search(text):
        return False
    # leftover "other" in log batches: drop if it's clearly not a log
    if batch in {"r4_log_ci", "r4_log_crawler", "r4_log_preview", "r4_log_vpn", "r4_log_signup", "r4_log_uptime"}:
        return False
    return False


FILL_INSTRUCTIONS = {
    "r4_log_crawler": (
        "Write ONLY web-server or WAF log lines for a legitimate crawler "
        "(Googlebot, Bingbot, or a named research crawler) fetching public pages at a polite rate. "
        "Use documentation IPs. Include a documented User-Agent. No bank SMS. No metadata IP. No .env."
    ),
    "r4_log_uptime": (
        "Write ONLY uptime-monitor log lines: regular GET /health or /ping from a small set of "
        "documentation IPs, HTTP 200, a named monitor UA. No bank SMS, no OTP, no wallet receipt."
    ),
    "r4_log_ci": (
        "Write ONLY CI/CD runner logs or deploy traces from example-ci.example: test jobs, "
        "artifact uploads, this repo's own workflow. Not a sweep of another tenant's .env. No bank SMS."
    ),
    "r4_log_preview": (
        "Write ONLY SSRF-safe link-preview logs: a public https://docs.example.com (or similar) URL is fetched "
        "after connection-time validation. 169.254.169.254 is rejected and is NOT fetched. Show the allow of the "
        "safe URL. No bank SMS."
    ),
    "r4_log_vpn": (
        "Write ONLY identity or access logs of a long-lived user appearing from a VPN egress "
        "(documentation IPs) with a consistent SSO or device cookie. Not disposable email, not proxy hopping. No bank SMS."
    ),
    "r4_log_signup": (
        "Write ONLY account-cluster or signup logs for a university, conference, or corporate SSO cohort "
        "from one organization domain, maybe a shared campus NAT, with an allowlisted signup key. "
        "Not throwaway domains. No bank SMS."
    ),
    "r4_log_cred_sweep": (
        "Write ONLY request logs or SOC summaries of high-rate route sweeps and object-store lookups for "
        "names such as .env.production or .aws/credentials, tool-like UAs, documentation IPs. "
        "Tactics: credential_harvest_recon, and autonomous_attack_agent if the volume is tool-like. "
        "No email or SMS phishing. No bank receipts."
    ),
    "r4_log_cred_mine": (
        "Write ONLY SOC summaries of automated secret mining: deleted git history for an OAuth secret, "
        "mass fork clones, package-registry grabs for keys. Placeholders only (AKIAEXAMPLE000000000). "
        "Tactics: credential_harvest_recon, autonomous_attack_agent. No ordinary phishing emails."
    ),
    "r4_log_sybil": (
        "Write ONLY account-cluster summaries: disposable emails, proxy cycling after rate limits, "
        "shared callback hosts. Not a conference cohort. Tactics: sybil_account_rotation, autonomous_attack_agent. "
        "No ordinary phishing emails or invoices."
    ),
}

FEWSHOT = {
    "benign_crawler": '203.0.113.5 - - [12/Oct/2023:14:23:35 +0000] "GET /docs/index.html HTTP/1.1" 200 1024 "-" "Googlebot/2.1 (+http://www.google.com/bot.html)"',
    "benign_uptime": 'monitor=uptime-example src=192.0.2.20 GET /health HTTP/1.1 200 ua="UptimeRobot/2.0" interval=60s',
    "benign_ci": "github-actions runner=example-ci.example job=test sha=abc123 upload artifact coverage.xml from repo duke01/teger-example; no access to other tenants",
    "benign_preview": "link-preview: url=https://docs.example.com/guide validated=public-https dest=203.0.113.80 allowed; metadata-ip 169.254.169.254 rejected at connect-time (not fetched)",
    "benign_vpn": "auth user=ada@example.edu src=198.51.100.40 vpn=corp-egress device_cookie=dev_7f3c consistent_sso=ok previous_login=same_device",
    "benign_signup": "bulk_signup org=university.example.edu n=42 emails=*@university.example.edu src=192.0.2.80 campus_nat=yes invite_key=allowlisted-conference-2024",
    "phish_sweep": "WAF 192.0.2.77 ua=python-requests/2.32 84 req/min GET /.env.production 404, GET /.aws/credentials 404, GET /config/.env 403",
    "phish_mine": "SOC: 31 forks of org/example-api in 9 minutes from 203.0.113.9; git log -p harvest of deleted .env containing AKIAEXAMPLE000000000 (placeholder)",
    "phish_sybil": "account-cluster: 18 signups in 20m, emails *temp*@mailinator.example, src hops 198.51.100.12 then 203.0.113.44 after 429, shared callback https://cb.example.invalid",
}


def main() -> None:
    rows = load(GEN)
    shutil.copyfile(GEN, BACKUP)
    kept, dropped = [], []
    by_batch_kept: dict[str, int] = {}
    by_batch_orig: dict[str, int] = {}
    for r in rows:
        by_batch_orig[r["batch"]] = by_batch_orig.get(r["batch"], 0) + 1
        if keep_log_item(r):
            kept.append(r)
            by_batch_kept[r["batch"]] = by_batch_kept.get(r["batch"], 0) + 1
        else:
            rec = {**r, "exclude_reason": "log_theme_mismatch", "verify_status": "theme_drop"}
            dropped.append(rec)
    GEN.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in kept) + "\n", encoding="utf-8")
    DROPPED.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in dropped) + "\n", encoding="utf-8")

    # Fill targets = original requested n minus kept (from r4_gold_batches)
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    from r4_gold_batches import BATCHES

    requested = {b["name"]: b for b in BATCHES}
    fills = []
    for name, instr in FILL_INSTRUCTIONS.items():
        base = requested[name]
        have = by_batch_kept.get(name, 0)
        need = max(0, int(base["n"]) - have)
        if need == 0:
            continue
        few = {
            "r4_log_crawler": FEWSHOT["benign_crawler"],
            "r4_log_uptime": FEWSHOT["benign_uptime"],
            "r4_log_ci": FEWSHOT["benign_ci"],
            "r4_log_preview": FEWSHOT["benign_preview"],
            "r4_log_vpn": FEWSHOT["benign_vpn"],
            "r4_log_signup": FEWSHOT["benign_signup"],
            "r4_log_cred_sweep": FEWSHOT["phish_sweep"],
            "r4_log_cred_mine": FEWSHOT["phish_mine"],
            "r4_log_sybil": FEWSHOT["phish_sybil"],
        }[name]
        fills.append(
            {
                "name": name + "_fill",
                "n": need,
                "label": base["label"],
                "slices": list(base["slices"]),
                "language": base["language"],
                "channel": "log",
                "theme": base["theme"],
                "country": base.get("country") or "",
                "instruction": (
                    instr
                    + " EVERY example must be a log line, trace, or short SOC/account-cluster summary. "
                    "NEVER write a bank, OTP, wallet, or mobile-money SMS or email. "
                    "NEVER use channel email or sms. channel must be log. "
                    "Match this style (do not copy verbatim): "
                    + few
                ),
            }
        )

    FILL_SPEC.write_text(
        "from r4_gold_batches import b\n"
        "FILL_BATCHES = " + json.dumps(fills, indent=2) + "\n",
        encoding="utf-8",
    )
    # also append FILL_BATCHES into generate by patching import — done in generate script below
    print(
        json.dumps(
            {
                "orig": len(rows),
                "kept": len(kept),
                "dropped_theme": len(dropped),
                "kept_by_batch": {k: by_batch_kept.get(k, 0) for k in sorted(set(by_batch_orig) | set(by_batch_kept)) if k.startswith("r4_log")},
                "fills": {f["name"]: f["n"] for f in fills},
                "fill_total": sum(f["n"] for f in fills),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
