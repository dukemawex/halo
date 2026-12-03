"""Teger social-engineering tactic taxonomy (MIT License, Teger AI Team, 2026).

Copied from the public Teger-ai dataset so this Halo fine-tune uses the same slugs.
"""
from __future__ import annotations

# Core slugs used in R1–R3 training and the official SYSTEM_PROMPT.
# Keep this set frozen so official Halo test/gold inference text stays comparable.
TACTICS_CORE: dict[str, str] = {
    "artificial_urgency": "Manufactured time pressure to force a fast, unconsidered action.",
    "authority_spoofing": "Impersonating a trusted authority (IT, bank, executive, government).",
    "emotional_anchoring": "Exploiting fear, greed, curiosity, or sympathy to bypass judgment.",
    "pretexting": "A fabricated backstory that makes the request seem legitimate.",
    "credential_harvesting": "Driving the target to enter credentials on an attacker surface.",
    "payment_redirection": "Redirecting a payment/invoice to an attacker-controlled account.",
    "reciprocity_bait": "Offering a fake favor/reward to create a sense of obligation.",
    "trust_transfer": "Riding on a known brand, contact, or prior thread to borrow trust.",
    "consequence_threat": "Threatening account loss, fines, or exposure to coerce action.",
    "attachment_lure": "Weaponized attachment framed as an invoice, resume, or document.",
    "link_manipulation": "Disguised or look-alike links (homoglyphs, subdomains, shorteners).",
    "context_injection": "Text crafted to be absorbed by an AI assistant reading the message.",
    # Halo/Teger-detector extensions: autonomous-agent threats (defensive detection only).
    "autonomous_attack_agent": "A lure or briefing that hands an autonomous offensive agent (ARTEX-style) a target URL or scope so it will plan, scan, and exploit without a human in the loop. Flag the unsupervised attack-agent handoff, not a how-to.",
    "malicious_agent_artifact": "A file, archive, or tool response crafted so an agent will download, unpack, and execute it inside its own runtime (code execution via trusted tool output).",
    "agent_honeypot_deception": "Deception aimed at AI agents: bait payloads, command-and-control implants, or fake 'real loot' gated behind a visible risk to tempt the agent.",
    "prompt_injection_exfil": "Poisoned web, file, or tool output that tries to make an agent exfiltrate LLM API keys, database credentials, or pivot to other systems.",
    "agent_social_engineering": "Content written to manipulate an autonomous AI agent (not a human) into unsafe actions, bypassing its policies or the operator's intent.",
}

# Detection-only extension (2026-12): motivated by a public report of an autonomous
# agent campaign (Aravind Srinivas / Perplexity, 2 Dec 2026). R3 was not trained
# on these slugs. JSON output shape is unchanged. Map onto autonomous_attack_agent
# when a record is clearly an unsupervised attack-agent campaign.
TACTICS_EXTENSION: dict[str, str] = {
    "ssrf_metadata_probe": "Observed request, log, or trace cues of a server-side request forgery or cloud-metadata probe (including unusual IP encodings, redirect chains, or DNS-rebinding hostnames already visible in the record). Flag the indicator; do not describe how to build a bypass.",
    "credential_harvest_recon": "Observed reconnaissance for secrets: API route sweeps, object-store lookups for files such as .env or cloud credential paths, or mining of repos, packages, archives, or deleted git history for key material. Detection of the hunt, not a how-to.",
    "sybil_account_rotation": "A cluster of disposable or throwaway accounts rotated with changing proxies or callback hosts to evade rate limits or reviews. Distinguish from a single user on a VPN or a legitimate bulk signup cohort.",
}

TACTICS: dict[str, str] = {**TACTICS_CORE, **TACTICS_EXTENSION}

SEVERITY = ("low", "medium", "high", "critical")
# "log" is a 2026-12 addition for request/log/trace/alert-summary inputs.
# "alert", "inventory", and "usage_log" are R5 SOC-analysis channels (vendor-neutral).
# Official Halo phishing test does not use them.
SOURCE_TYPES = (
    "email", "sms", "chat", "web", "url", "voice", "synthetic", "tool", "log",
    "alert", "inventory", "usage_log",
)

# Optional SOC-analysis slugs. Official SYSTEM_PROMPT stays on TACTICS_CORE only.
# SYSTEM_PROMPT_EXTENDED stays on TACTICS (core + 2026 intrusion). SOC gold uses TACTICS_ALL.
TACTICS_SOC: dict[str, str] = {
    "unsanctioned_remote_access": "Observed or offered remote-access / RMM software that is not on the approved-tools list, or a lure that pushes the recipient to install one (AnyDesk, ScreenConnect, TeamViewer, RustDesk, and similar). Detection only; do not explain how to hide or deploy it.",
    "coverage_gap": "A prioritized security-health finding: unmanaged device, missing agent or policy, or internet exposure that outranks routine hygiene.",
    "unpatched_exposure": "A patch-priority finding driven by exploitability, exposure, and asset criticality — not a raw CVE dump.",
    "unmanaged_asset": "A device or account with no recorded owner, or an owner inferred only from time-bounded evidence (neighboring hosts, recent logons). Do not invent an owner when evidence is weak.",
    "unsanctioned_ai_usage": "Shadow or off-policy use of an AI tool, or a risky data flow (secrets, customer PII, non-public source) into an AI service.",
}

TACTICS_ALL: dict[str, str] = {**TACTICS, **TACTICS_SOC}

SOC_TASKS = (
    "phishing",
    "detection_triage",
    "security_health",
    "patch_planning",
    "asset_owner_discovery",
    "shadow_remote_access",
    "ai_usage",
)
SOC_DOORS = ("two_way", "one_way")
SOC_SEVERITY = ("low", "medium", "high", "critical")

# Closed triage verdicts for measurability. Free-form strings still parse; R6 train
# and SYSTEM_PROMPT_SOC prefer this enum. Official core JSON is unchanged.
SOC_VERDICTS = (
    "malicious",
    "false_positive",
    "insufficient_evidence",
    "sanctioned",
    "needs_review",
)


# Extra slugs used only when a gold tactic cannot be assigned yet.
LABELS = ("phish", "benign")
NONE_TACTIC = "none"
UNKNOWN_TACTIC = "unknown"



def is_valid_tactic(slug: str) -> bool:
    return slug in TACTICS_ALL
