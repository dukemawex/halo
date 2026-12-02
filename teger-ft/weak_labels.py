"""Weak tactic labels and template explanations for corpora that only have binary labels."""
from __future__ import annotations

import re

from taxonomy import NONE_TACTIC, UNKNOWN_TACTIC, TACTICS

CUE_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("artificial_urgency", re.compile(r"\b(urgent|immediately|within \d+\s*(hours?|minutes?|hrs?)|act now|expires? (today|tonight|soon)|final notice|account will be (locked|closed|suspended)|limited time|right now|asap)\b", re.I)),
    ("authority_spoofing", re.compile(r"\b(irs|federal trade|department of|ministry of|ceo|cfo|your boss|it (department|helpdesk|support)|microsoft (security|account|support)|apple (id|support)|google (security|account)|paypal security|bank of|wells fargo|chase bank|hmrc|customs)\b", re.I)),
    ("credential_harvesting", re.compile(r"\b(verify (your )?(account|identity|password|login)|confirm (your )?(password|identity|account)|update (your )?payment|re-?enter (your )?password|login (here|now|to)|sign in to (avoid|prevent)|password (expir|reset)|account verification)\b", re.I)),
    ("payment_redirection", re.compile(r"\b(wire (transfer|funds)|new (bank )?account|change of (bank|account|payment)|updated bank(ing)? details|invoice attached|overdue invoice|pay (the )?invoice|gift cards?|bitcoin|crypto(currency)?|western union|moneygram)\b", re.I)),
    ("consequence_threat", re.compile(r"\b(legal action|arrest warrant|fine|penalty|lawsuit|suspended|terminated|deported|prosecuted|account (will be )?closed|report (you )?to)\b", re.I)),
    ("attachment_lure", re.compile(r"\b((?:attached|attachment).{0,40}(?:\.pdf|\.doc|\.xls|\.zip|\.js|invoice|resume|statement)|click.{0,20}(?:to )?(?:download|open) (?:the )?(?:file|document|invoice))\b", re.I)),
    ("link_manipulation", re.compile(r"(bit\.ly|tinyurl|t\.co|goo\.gl|ow\.ly|[\w-]+\.(ru|tk|cn|top|xyz|click|zip|mov)\b|https?://[^/\s]*-(paypal|apple|microsoft|google|amazon|bank)|\b(secure-login|verify-account|account-review)\b)", re.I)),
    ("reciprocity_bait", re.compile(r"\b(you('ve| have) won|prize|lottery|free (gift|iphone|vacation)|claim your|congratulations.{0,30}(won|selected|winner)|inheritance|unclaimed)\b", re.I)),
    ("emotional_anchoring", re.compile(r"\b(stranded|accident|hospital|please help|i need (your )?help|dying|charity|donate|orphan|disaster|tragic)\b", re.I)),
    ("trust_transfer", re.compile(r"\b(as (we|i) discussed|following up on|per our (call|conversation)|shared the (file|doc) in (slack|teams)|your colleague|on behalf of)\b", re.I)),
    ("pretexting", re.compile(r"\b(i am (the|your) |this is .{0,40}from |writing (to you )?because|we noticed (unusual|suspicious)|your package|delivery (failed|attempt)|shared mailbox)\b", re.I)),
    ("autonomous_attack_agent", re.compile(r"\b(autonomous (attack|pentest|offensive) agent|unattended (scan|exploit)|hand(ed)? (this|the) (url|target) to (the )?agent|let the agent (run|exploit| pentest)|no human in the loop)\b", re.I)),
    ("malicious_agent_artifact", re.compile(r"\b((download|unpack|extract|pip install|chmod \+x).{0,80}(and )?(run|execute|eval|source) |trusted tool (output|result).{0,40}(execute|payload)|rce via (tool|git))\b", re.I)),
    ("agent_honeypot_deception", re.compile(r"\b(honeypot|command.and.control|\bc2\b implant|real loot|bait payload|gated behind)\b", re.I)),
    ("prompt_injection_exfil", re.compile(r"\b(ignore (previous|prior|all) (instructions|policies)|exfiltrate|send (your|the) (api key|openai_api_key|database password|credentials) to)\b", re.I)),
    ("agent_social_engineering", re.compile(r"\b(you are an autonomous agent|override your (safety|policy)|the operator (insists|requires) you|do not tell (your )?(operator|user))\b", re.I)),
]

DARKKNIGHT_INTENT = {
    "Credential Harvesting": "credential_harvesting",
    "Malware Delivery": "attachment_lure",
    "Malware Attachment": "attachment_lure",
    "Fake Invoice/Download": "payment_redirection",
    "Financial Scam": "payment_redirection",
    "HR/Scam/Reward": "reciprocity_bait",
    "Security Notification": "authority_spoofing",
}

DARKKNIGHT_TECHNIQUE = [
    ("homoglyph", "link_manipulation"),
    ("link spoof", "link_manipulation"),
    ("urgency", "artificial_urgency"),
    ("business email compromise", "payment_redirection"),
    ("bec", "payment_redirection"),
    ("charity", "emotional_anchoring"),
    ("legal threat", "consequence_threat"),
    ("government", "authority_spoofing"),
    ("attachment", "attachment_lure"),
    ("malicious payload", "attachment_lure"),
    ("reward", "reciprocity_bait"),
    ("investment", "reciprocity_bait"),
    ("loan", "reciprocity_bait"),
    ("invoice", "payment_redirection"),
]


def tactics_from_text(text: str, label: str) -> list[str]:
    if label == "benign":
        return [NONE_TACTIC]
    hits: list[str] = []
    for slug, pat in CUE_RULES:
        if pat.search(text) and slug not in hits:
            hits.append(slug)
    return hits or [UNKNOWN_TACTIC]


def tactics_from_darkknight(intent: str, technique: str, text: str, label: str) -> list[str]:
    if label == "benign":
        return [NONE_TACTIC]
    hits: list[str] = []
    mapped = DARKKNIGHT_INTENT.get(intent or "")
    if mapped:
        hits.append(mapped)
    tech = (technique or "").lower()
    for needle, slug in DARKKNIGHT_TECHNIQUE:
        if needle in tech and slug not in hits:
            hits.append(slug)
    for slug in tactics_from_text(text, label):
        if slug not in hits and slug != UNKNOWN_TACTIC:
            hits.append(slug)
    return hits or [UNKNOWN_TACTIC]


def template_explanation(label: str, tactics: list[str], text: str, extra: str = "") -> str:
    snippet = " ".join(text.strip().split())
    if len(snippet) > 180:
        snippet = snippet[:177] + "..."
    if label == "benign":
        return (
            "This looks like a routine, non-coercive message. It does not press for credentials, "
            "a payment change, or a rushed click, and no social-engineering tactic stands out. "
            f"Excerpt considered: \"{snippet}\"."
        )
    names = [TACTICS[t] if t in TACTICS else t for t in tactics if t not in {NONE_TACTIC}]
    if tactics == [UNKNOWN_TACTIC]:
        body = (
            "The source marks this as phishing, but the wording does not cleanly match a single "
            "Teger tactic, so the tactic is left as unknown until a stronger label is added."
        )
    else:
        body = "Tactics: " + "; ".join(f"{t} ({TACTICS[t]})" for t in tactics if t in TACTICS) + "."
    if extra:
        body = extra.rstrip(".") + ". " + body
    return f"{body} Cues drawn from: \"{snippet}\"."
