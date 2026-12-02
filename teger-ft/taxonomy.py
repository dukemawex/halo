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
SOURCE_TYPES = ("email", "sms", "chat", "web", "url", "voice", "synthetic", "tool", "log")

# Extra slugs used only when a gold tactic cannot be assigned yet.
LABELS = ("phish", "benign")
NONE_TACTIC = "none"
UNKNOWN_TACTIC = "unknown"



def is_valid_tactic(slug: str) -> bool:
    return slug in TACTICS
