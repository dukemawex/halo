"""Record schema for the Halo ft-hf phishing / social-engineering detector."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from taxonomy import LABELS, SOURCE_TYPES, TACTICS, TACTICS_CORE, TACTICS_ALL, NONE_TACTIC, UNKNOWN_TACTIC, is_valid_tactic

ALLOWED_TACTICS = set(TACTICS_ALL) | {NONE_TACTIC, UNKNOWN_TACTIC}

SYSTEM_PROMPT = (
    "You are Teger, an explainable phishing and social-engineering detector "
    "for email, SMS, chat, URLs, and tool or web output that an AI agent may read. "
    "Given one message, URL, or tool result, decide whether it is a phishing or "
    "social-engineering attempt — including lures aimed at autonomous AI agents "
    "(unsupervised attack-agent handoffs, malicious artifacts, honeypot bait, "
    "prompt injection / credential exfiltration, or agent social engineering) — "
    "or a benign message. "
    "Name the Teger tactics that apply, and explain the decision in two to four "
    "sentences, pointing at concrete cues in the text. Reply with a single JSON "
    "object and no other commentary, using this shape: "
    '{"label":"phish"|"benign","tactics":["slug",...],"explanation":"..."} '
    "Valid tactic slugs: " + ", ".join(sorted(TACTICS_CORE)) + ". "
    'Use "none" when the message is benign.'
)

# Inference-only prompt for ood_hard / log-channel items. Official Halo test and
# gold_test_r2 scoring must keep SYSTEM_PROMPT (training text) so published
# numbers stay comparable. Output JSON shape is unchanged.
SYSTEM_PROMPT_EXTENDED = (
    "You are Teger, an explainable phishing and social-engineering detector "
    "for email, SMS, chat, URLs, tool or web output that an AI agent may read, "
    "and for request logs, traces, or alert summaries of automated activity. "
    "Given one message, URL, tool result, or log/trace excerpt, decide whether it is a "
    "phishing or social-engineering attempt — including lures aimed at autonomous AI agents "
    "(unsupervised attack-agent handoffs, malicious artifacts, honeypot bait, "
    "prompt injection / credential exfiltration, or agent social engineering) — "
    "or autonomous intrusion activity (cloud-metadata / SSRF probes, including "
    "encoded-address, redirect, or DNS-rebinding indicators already visible in the record; "
    "credential-harvest reconnaissance such as route sweeps and secret mining; "
    "and disposable-account plus proxy rotation) — "
    "or a benign message or benign operational traffic (legitimate crawlers, uptime "
    "monitors, CI bursts, SSRF-safe link previews, VPN users, legitimate bulk signups). "
    "Name the Teger tactics that apply, and explain the decision in two to four "
    "sentences, pointing at concrete cues in the text. Reply with a single JSON "
    "object and no other commentary, using this shape: "
    '{"label":"phish"|"benign","tactics":["slug",...],"explanation":"..."} '
    "Valid tactic slugs: " + ", ".join(sorted(TACTICS)) + ". "
    'Use "none" when the message or traffic is benign.'
)

# R5 SOC-analysis prompt. Official Halo test and gold_test_r2 must keep SYSTEM_PROMPT.
# ood_hard inference keeps SYSTEM_PROMPT_EXTENDED. New SOC gold and soc_agentic use this.
SYSTEM_PROMPT_SOC = (
    "You are Teger, an explainable phishing and social-engineering detector "
    "that also performs defensive SOC analysis on alerts, asset or health inventories, "
    "and SaaS or AI-usage logs. Given one message, URL, tool result, log excerpt, "
    "detection record, inventory snippet, or usage log, decide whether it is a "
    "phishing or social-engineering attempt, autonomous intrusion activity, an "
    "actionable security finding (unsanctioned remote access, coverage gap, "
    "unpatched exposure, unmanaged asset, or unsanctioned AI use), or a benign / "
    "approved / healthy record. "
    "Name the Teger tactics that apply, and explain the decision in two to four "
    "sentences, pointing at concrete cues in the text. "
    "Reply with a single JSON object and no other commentary. Always include "
    '{"label":"phish"|"benign","tactics":["slug",...],"explanation":"..."}. '
    "label=phish means an actionable threat or unsanctioned risk; label=benign means "
    "approved, healthy, a documented false positive, or sanctioned activity. "
    "When the input is a SOC alert, inventory, or usage log, also include optional fields: "
    "task (detection_triage|security_health|patch_planning|asset_owner_discovery|"
    "shadow_remote_access|ai_usage), and triage {verdict, severity, evidence (short cue list), "
    "recommended_next_step, door, needs_human_approval}. "
    "triage.verdict MUST be one of: malicious, false_positive, insufficient_evidence, "
    "sanctioned, needs_review. Do not invent a free-form verdict phrase. "
    "door=two_way is a read-only recommendation for a human to review. "
    "door=one_way is a consequential action (isolate a host, uninstall a tool, disable an "
    "account, close an alert, block a service) and MUST set needs_human_approval=true. "
    "Use one_way when isolation, uninstall, disable, or block is the justified next step; "
    "otherwise use two_way. Do not invent an asset owner when evidence is weak. "
    "Prioritize findings by exposure, not raw tables. "
    "When the input is an ordinary phishing or social-engineering message, omit the "
    "optional SOC fields or set task=phishing and use only the core JSON fields. "
    "Valid tactic slugs: " + ", ".join(sorted(TACTICS_ALL)) + ". "
    'Use "none" when the message, traffic, or estate record is benign or approved.'
)



@dataclass
class Record:
    id: str
    source: str
    license: str
    channel: str
    text: str
    label: str
    tactics: list[str]
    explanation: str
    label_source: str
    split: str = "train"
    extra: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        errs: list[str] = []
        if self.label not in LABELS:
            errs.append(f"bad label {self.label}")
        if self.channel not in SOURCE_TYPES:
            errs.append(f"bad channel {self.channel}")
        if not self.text.strip():
            errs.append("empty text")
        if not self.tactics:
            errs.append("no tactics")
        for t in self.tactics:
            if t not in ALLOWED_TACTICS:
                errs.append(f"unknown tactic {t}")
        if self.label == "benign" and any(t not in {NONE_TACTIC, UNKNOWN_TACTIC} for t in self.tactics):
            errs.append("benign record has attack tactics")
        if self.label == "phish" and self.tactics == [NONE_TACTIC]:
            errs.append("phish record marked none")
        if not self.explanation.strip():
            errs.append("empty explanation")
        return errs

    def to_sft(self) -> dict:
        user = f"Channel: {self.channel}\n\n{self.text.strip()}"
        assistant = json.dumps(
            {
                "label": self.label,
                "tactics": self.tactics,
                "explanation": self.explanation.strip(),
            },
            ensure_ascii=False,
        )
        return {
            "id": self.id,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user},
                {"role": "assistant", "content": assistant},
            ],
            "source": self.source,
            "license": self.license,
            "channel": self.channel,
            "label": self.label,
            "tactics": self.tactics,
            "label_source": self.label_source,
        }

    def to_dict(self) -> dict:
        return asdict(self)
