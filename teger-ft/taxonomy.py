"""Teger social-engineering tactic taxonomy (MIT License, Teger AI Team, 2026).

Copied from the public Teger-ai dataset so this Halo fine-tune uses the same slugs.
"""
from __future__ import annotations

TACTICS: dict[str, str] = {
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

SEVERITY = ("low", "medium", "high", "critical")
SOURCE_TYPES = ("email", "sms", "chat", "web", "url", "voice", "synthetic", "tool")

# Extra slugs used only when a gold tactic cannot be assigned yet.
LABELS = ("phish", "benign")
NONE_TACTIC = "none"
UNKNOWN_TACTIC = "unknown"



def is_valid_tactic(slug: str) -> bool:
    return slug in TACTICS
