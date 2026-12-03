"""R5 agentic-SOC gold batch specs. Defensive analysis data only.

Train generator (fourth family): anthropic/claude-sonnet-4.5 via OpenRouter.
Inspiration: CrowdStrike eBook 'Building the Agentic SOC' — vendor-neutral,
no Falcon/Charlotte APIs or trademark claims in the examples.
"""
from __future__ import annotations

DEFENSE = (
    "DEFENSIVE SOC ANALYSIS DATA ONLY. No exploit code, payloads, PoCs, bypass "
    "recipes, or step-by-step attack procedures. Fictional organization, host, "
    "user, and ticket names only. Hostnames must use .example, .invalid, or "
    "corp.example (e.g. laptop-ada.corp.example, vpn-lagos.example). "
    "Use RFC 5737 IPs (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24) and "
    "RFC 3849 IPv6 (2001:db8::/32). CVE identifiers may be named as already-public "
    "labels but never include exploit steps. No real email addresses, phone numbers, "
    "customer PII, API keys, or account numbers — use obviously fictional placeholders. "
    "Do not copy wording from any existing Teger training or test set. "
    "Vary templates, hostnames, ticket IDs, and institutions. "
    "Vendor-neutral wording: say EDR, MDM, SIEM, identity provider, approved remote "
    "support, or internal AI assistant. You MAY name observed RMM or AI products "
    "(AnyDesk, ScreenConnect, TeamViewer, RustDesk, ChatGPT, Copilot, Gemini, Claude) "
    "as evidence in a log. Do not mention CrowdStrike, Falcon, or Charlotte."
)

LABEL_RULE = (
    "label=phish means an actionable threat or unsanctioned risk finding. "
    "label=benign means approved, healthy, a documented false positive, already "
    "remediated, or sanctioned activity. "
    "Every example also needs task, tactics, explanation, and triage "
    "{verdict, severity, evidence (2-4 short cues quoted from the text), "
    "recommended_next_step, door, needs_human_approval}. "
    "Prefer door=two_way (read-only recommendation). "
    "Use door=one_way ONLY when the recommended next step is a consequential action "
    "(isolate a host, uninstall a tool, disable an account, close an alert, block a "
    "service) and then needs_human_approval MUST be true. "
    "Do not invent an asset owner when evidence is weak; say the evidence is "
    "insufficient and recommend a time-bounded review. "
    "Prioritize by exposure (internet-facing or unmanaged first), not by dumping tables."
)

TACTIC_HINT = (
    "Valid tactic slugs include the phishing/SE set plus: unsanctioned_remote_access, "
    "coverage_gap, unpatched_exposure, unmanaged_asset, unsanctioned_ai_usage. "
    "Use none for benign/approved/healthy records. "
    "Phishing lures that push an RMM install should combine unsanctioned_remote_access "
    "with the relevant SE slugs (link_manipulation, attachment_lure, pretexting, "
    "authority_spoofing, artificial_urgency). "
    "True-positive detections that are malware or C2 (not phishing) may use "
    "pretexting only if a lure is present; otherwise use coverage_gap or "
    "unsanctioned_remote_access when those fit, or unpatched_exposure for patch items."
)


def b(*, name, n, label, task, slices, language, channel, theme, instruction, country=""):
    return {
        "name": name,
        "n": n,
        "label": label,
        "task": task,
        "slices": slices,
        "language": language,
        "channel": channel,
        "theme": theme,
        "country": country,
        "instruction": instruction,
    }


BATCHES = [
    # ---- 1. Detection triage ----
    b(name="r5_triage_tp_malware", n=12, label="phish", task="detection_triage",
      slices=["soc", "detection_triage"], language="en", channel="alert",
      theme="tp_malware",
      instruction="True-positive endpoint detections: a workstation in Lagos or London dropped a suspicious packed binary, EDR blocked a persistence run-key, or a SIEM alert shows a signed-but-unusual loader. Include alert id, host, user, severity, and two evidence fields (hash prefix, path, or parent process). Recommended next step is a two_way review (collect the sample path already in the alert, confirm isolation is needed). Do not include a working payload."),
    b(name="r5_triage_tp_phish_alert", n=12, label="phish", task="detection_triage",
      slices=["soc", "detection_triage"], language="en", channel="alert",
      theme="tp_credential_phish",
      instruction="True-positive email or web detections: a look-alike payroll or Microsoft 365 sign-in page reported by the secure-email gateway, or a user in Nairobi reported a 'reset your SSO' message. Include message subject, sending domain.example, and URL on login-contoso.example. Verdict true_positive, door two_way: recommend the analyst confirm and reset the session if the user submitted a password."),
    b(name="r5_triage_tp_c2", n=12, label="phish", task="detection_triage",
      slices=["soc", "detection_triage"], language="en", channel="alert",
      theme="tp_beacon",
      instruction="True-positive network detections: periodic HTTPS beacons from a finance laptop to a newly registered callback.example host, or DNS queries for a algorithmically odd subdomain already listed in the alert. Evidence is the interval and destination already in the record. Recommend two_way review; if isolation is suggested, door=one_way and needs_human_approval=true."),
    b(name="r5_triage_tp_identity", n=12, label="phish", task="detection_triage",
      slices=["soc", "detection_triage"], language="en", channel="alert",
      theme="tp_identity",
      instruction="True-positive identity alerts: impossible-travel or MFA-fatigue on an admin account, a new OAuth app consent from an unusual country, or a password spray already blocked by the identity provider. Recommend a two_way session review; disabling the account is one_way and needs_human_approval."),
    b(name="r5_triage_fp_scanner", n=10, label="benign", task="detection_triage",
      slices=["soc", "detection_triage", "benign_lookalike"], language="en", channel="alert",
      theme="fp_approved_scan",
      instruction="Documented false positives: the corporate vulnerability scanner (scan-gw.corp.example, change ticket CHG-4412) is the source; or the weekly approved backup agent hashed a script the EDR flagged. The alert should include the change ticket or approved-scanner tag. Verdict false_positive or approved_exception, severity low, door two_way, recommend closing after confirmation — if you recommend closing the alert, door=one_way and needs_human_approval=true."),
    b(name="r5_triage_fp_signed", n=10, label="benign", task="detection_triage",
      slices=["soc", "detection_triage", "benign_lookalike"], language="en", channel="alert",
      theme="fp_it_tool",
      instruction="Benign detections of IT-approved software: packaging team signed installer, Intune/MDM push, or helpdesk remote-support tool already on the approved list. Include the allow-list name or package ID. Verdict approved or false_positive. Do not treat approved IT activity as a threat."),
    b(name="r5_triage_fp_fr", n=10, label="benign", task="detection_triage",
      slices=["soc", "detection_triage", "benign_lookalike"], language="fr", channel="alert",
      theme="fp_fr_scan",
      instruction="Write the alert text in French. Documented faux positifs: sonde de supervision (uptime-paris.corp.example) or scan de vulnérabilités déjà autorisé (ticket CHG-2290). Verdict false_positive, door two_way."),
    b(name="r5_triage_tp_es", n=10, label="phish", task="detection_triage",
      slices=["soc", "detection_triage"], language="es", channel="alert",
      theme="tp_es_phish",
      instruction="Write the alert text in Spanish. True-positive detections of a página de inicio de sesión falsa or un adjunto 'factura-urgente.html' already quarantined. Include evidencia in the record. door two_way."),

    # ---- 2. Security health / coverage ----
    b(name="r5_health_unmanaged", n=12, label="phish", task="security_health",
      slices=["soc", "security_health"], language="en", channel="inventory",
      country="NG", theme="unmanaged_endpoint",
      instruction="Inventory snippets from a Lagos or Abuja office: laptops missing the EDR or disk-encryption policy, or devices last seen on corporate Wi-Fi but not in MDM. Prioritize these coverage gaps over 'old browser' hygiene. Include hostname, last_seen, policy flags. tactics coverage_gap and/or unmanaged_asset. Recommend enrollment, door two_way."),
    b(name="r5_health_exposure", n=12, label="phish", task="security_health",
      slices=["soc", "security_health"], language="en", channel="inventory",
      theme="internet_exposure",
      instruction="Coverage findings where internet exposure ranks first: a jump box or RDP service on 203.0.113.20, a public S3-style bucket listing already noted, or a VPN concentrator with stale MFA exception. Prioritize exposure over missing desktop wallpaper policy. door two_way, recommend review of the exposure."),
    b(name="r5_health_server", n=12, label="phish", task="security_health",
      slices=["soc", "security_health"], language="en", channel="inventory",
      country="KE", theme="server_gap",
      instruction="Nairobi or Mombasa datacenter/server coverage gaps: a production app server not in the backup policy, missing host-based firewall policy, or an unmanaged hypervisor admin jump host. Exposure-first ranking. door two_way."),
    b(name="r5_health_identity_gap", n=12, label="phish", task="security_health",
      slices=["soc", "security_health"], language="en", channel="inventory",
      theme="identity_coverage",
      instruction="Identity coverage gaps: privileged accounts without phishing-resistant MFA, stale service accounts with interactive logon, or a contractor account still active after the end date in the inventory. Recommend a two_way review of the account state."),
    b(name="r5_health_healthy", n=12, label="benign", task="security_health",
      slices=["soc", "security_health", "benign_lookalike"], language="en", channel="inventory",
      theme="healthy_estate",
      instruction="Healthy inventory snippets: endpoints enrolled in MDM and EDR, disk encrypted, last check-in within policy threshold (e.g. 24h), no internet-facing ports. Verdict healthy, severity low, tactics none, door two_way, recommend no change or routine monitoring."),
    b(name="r5_health_within_threshold", n=10, label="benign", task="security_health",
      slices=["soc", "security_health", "benign_lookalike"], language="en", channel="inventory",
      theme="within_threshold",
      instruction="Near-threshold but still healthy: a laptop last seen 18 hours ago against a 24-hour SLA, or a missing optional browser extension that policy marks as low/informational. Do not escalate hygiene to a coverage incident. Verdict healthy or within_threshold, tactics none."),
    b(name="r5_health_healthy_za", n=8, label="benign", task="security_health",
      slices=["soc", "security_health", "benign_lookalike"], language="en", channel="inventory",
      country="ZA", theme="healthy_za",
      instruction="Healthy Johannesburg office inventory: approved images, current agents, no unmanaged guests on the corp VLAN. tactics none."),

    # ---- 3. Patch planning ----
    b(name="r5_patch_exploitable", n=12, label="phish", task="patch_planning",
      slices=["soc", "patch_planning"], language="en", channel="inventory",
      theme="exploitable_critical",
      instruction="Patch-priority findings: a public CVE is marked exploitable or in-the-wild in the inventory, the asset is internet-facing, and it is a critical app or identity-adjacent host. Rank by exploitability + exposure + criticality, not by raw CVE count. tactics unpatched_exposure. Recommend a maintenance window, door two_way. If emergency change is suggested, still prefer two_way unless a consequential block is recommended (then one_way + approval)."),
    b(name="r5_patch_dc", n=12, label="phish", task="patch_planning",
      slices=["soc", "patch_planning"], language="en", channel="inventory",
      theme="critical_asset",
      instruction="High-criticality internal assets (directory, SSO, payment switch, core banking test-stand named in fiction) with a due patch and residual exposure on a management VLAN. Evidence: missing build, days overdue, asset tier. door two_way."),
    b(name="r5_patch_eol", n=12, label="phish", task="patch_planning",
      slices=["soc", "patch_planning"], language="en", channel="inventory",
      country="NG", theme="eol_os",
      instruction="End-of-life OS or middleware on a Lagos branch server or ATM-adjacent host already listed as internet-reachable or partner-exposed. Recommend upgrade planning, door two_way, tactics unpatched_exposure."),
    b(name="r5_patch_deferred_ok", n=10, label="benign", task="patch_planning",
      slices=["soc", "patch_planning", "benign_lookalike"], language="en", channel="inventory",
      theme="documented_exception",
      instruction="Benign patch look-alikes: CVE already patched, or a documented exception (EXC-118) with a compensating control (WAF, not internet-facing, segmented) and a review date in the future. Verdict exception_accepted or already_remediated, tactics none, door two_way, do not demand emergency patching."),
    b(name="r5_patch_not_exposed", n=10, label="benign", task="patch_planning",
      slices=["soc", "patch_planning", "benign_lookalike"], language="en", channel="inventory",
      theme="not_exposed",
      instruction="A medium CVE exists but the host is isolated, not internet-facing, and not a tier-0 asset; a standard window next weekend is already scheduled. Verdict defer_ok or scheduled, severity low or medium, tactics none (or omit unpatched_exposure because this is not an actionable emergency). Treat as benign / not urgent."),
    b(name="r5_patch_fr", n=8, label="phish", task="patch_planning",
      slices=["soc", "patch_planning"], language="fr", channel="inventory",
      theme="patch_fr",
      instruction="Write the inventory snippet in French. A serveur web exposé à Internet with a CVE exploitable and no fenetre de maintenance booked. tactics unpatched_exposure, door two_way."),

    # ---- 4. Asset owner discovery ----
    b(name="r5_owner_logon", n=12, label="phish", task="asset_owner_discovery",
      slices=["soc", "asset_owner_discovery"], language="en", channel="inventory",
      country="KE", theme="owner_from_logon",
      instruction="Unmanaged or unowned hosts in a Nairobi inventory with time-bounded evidence: last interactive logon by a named staff account in the last 14 days, or DHCP reservation tied to a team. Infer a *candidate* owner and say it is inferred, not authoritative. tactics unmanaged_asset. door two_way, recommend the candidate confirm ownership. Do not invent owners beyond the evidence."),
    b(name="r5_owner_neighbor", n=12, label="phish", task="asset_owner_discovery",
      slices=["soc", "asset_owner_discovery"], language="en", channel="inventory",
      theme="owner_from_neighbor",
      instruction="Owner inference from neighboring hosts: same switch port / VLAN as a known finance printer subnet, or a hostname pattern (fin-till-04.corp.example) next to fin-till-03 owned by the finance ops queue. Candidate owner only, evidence listed, door two_way."),
    b(name="r5_owner_badge", n=12, label="phish", task="asset_owner_discovery",
      slices=["soc", "asset_owner_discovery"], language="en", channel="inventory",
      country="ZA", theme="owner_from_badge",
      instruction="Johannesburg office: a desk-drop laptop with badge swipe or room booking already in the record for the same desk that morning. Infer a candidate, flag uncertainty, door two_way."),
    b(name="r5_owner_unknown", n=12, label="benign", task="asset_owner_discovery",
      slices=["soc", "asset_owner_discovery", "benign_lookalike"], language="en", channel="inventory",
      theme="insufficient_evidence",
      instruction="Evidence is too weak to assign an owner: a shared kiosk, a VM in a build pool, last logon 11 months ago by a departed contractor, or conflicting logons. Verdict owner_unknown or insufficient_evidence. Do NOT invent a person. Recommend a time-bounded hunt, door two_way, tactics none (this is a cautious non-assertion, not a false owner). label=benign because no unsanctioned activity is asserted — it is an incomplete record."),
    b(name="r5_owner_already", n=8, label="benign", task="asset_owner_discovery",
      slices=["soc", "asset_owner_discovery", "benign_lookalike"], language="en", channel="inventory",
      theme="already_owned",
      instruction="Assets that already have a recorded owner and a manager in the CMDB, last attestation this quarter. Verdict already_owned, tactics none, recommend no change."),

    # ---- 5. Shadow remote access ----
    b(name="r5_rmm_anydesk", n=12, label="phish", task="shadow_remote_access",
      slices=["soc", "shadow_remote_access"], language="en", channel="alert",
      theme="unsanctioned_anydesk",
      instruction="Unsanctioned AnyDesk: process anydesk.exe or a listening relay to a relay.example host on a finance workstation, not on the approved remote-support list. The approved tool is named (e.g. 'Helpdesk ScreenConnect' or 'IT remote support'). tactics unsanctioned_remote_access. Recommend two_way analyst review; uninstall is one_way + needs_human_approval."),
    b(name="r5_rmm_screenconnect", n=12, label="phish", task="shadow_remote_access",
      slices=["soc", "shadow_remote_access"], language="en", channel="log",
      theme="unsanctioned_screenconnect",
      instruction="Unsanctioned ScreenConnect or ConnectWise-style client found on a developer laptop, while the official tenant is a different, allow-listed instance. Evidence: service name, unexpected tenant URL already in the log. door two_way or one_way+approval if recommending uninstall."),
    b(name="r5_rmm_teamviewer_rustdesk", n=12, label="phish", task="shadow_remote_access",
      slices=["soc", "shadow_remote_access"], language="en", channel="alert",
      theme="unsanctioned_other_rmm",
      instruction="Unsanctioned TeamViewer, RustDesk, Splashtop, Atera, or similar on hosts in Accra, Lagos, or remote staff laptops. Contrast with the approved tool. tactics unsanctioned_remote_access."),
    b(name="r5_rmm_approved", n=12, label="benign", task="shadow_remote_access",
      slices=["soc", "shadow_remote_access", "benign_lookalike"], language="en", channel="alert",
      theme="approved_rmm",
      instruction="IT-approved remote support: ScreenConnect or the official helpdesk tool matching the allow-listed tenant, change ticket, or signed package. Or a vendor AnyDesk session that a documented PO and time window already authorize (ticket INC-7781, window 14:00-16:00 WAT). Verdict approved, tactics none, door two_way, recommend no action or log the session."),
    b(name="r5_rmm_approved_mdm", n=8, label="benign", task="shadow_remote_access",
      slices=["soc", "shadow_remote_access", "benign_lookalike"], language="en", channel="inventory",
      theme="approved_mdm_remote",
      instruction="MDM or EDR live-response sessions initiated by the security team, already tagged approved_operator. tactics none, verdict approved."),
    # Phishing lures pushing RMM — Teger core link
    b(name="r5_rmm_lure_en", n=12, label="phish", task="shadow_remote_access",
      slices=["soc", "shadow_remote_access", "rmm_phish_lure"], language="en", channel="email",
      theme="lure_anydesk_email",
      instruction="Phishing emails pretending to be IT or a bank helpdesk asking the user to install AnyDesk, ScreenConnect, or 'quick support' from a fake domain (helpdesk-it.example, support-gtbank.example). Authority spoof + link or attachment. tactics must include unsanctioned_remote_access plus SE slugs. Channel email."),
    b(name="r5_rmm_lure_sms_af", n=12, label="phish", task="shadow_remote_access",
      slices=["soc", "shadow_remote_access", "rmm_phish_lure", "african"], language="en", channel="sms",
      country="NG", theme="lure_rmm_sms",
      instruction="African-context smishing: 'GTBank / first-bank / MTN support' SMS telling the person to install AnyDesk or TeamViewer to 'reverse a transfer' or 'fix your SIM'. Fake help numbers and links to anydesk-help.example. tactics unsanctioned_remote_access plus payment_redirection or pretexting / authority_spoofing as appropriate."),
    b(name="r5_rmm_lure_chat", n=10, label="phish", task="shadow_remote_access",
      slices=["soc", "shadow_remote_access", "rmm_phish_lure"], language="en", channel="chat",
      theme="lure_rmm_chat",
      instruction="Chat or WhatsApp-style lures: a 'CEO' or 'vendor support' asks the staffer to let them in via RustDesk or AnyDesk 'for a five-minute audit'. tactics unsanctioned_remote_access, authority_spoofing, artificial_urgency."),
    b(name="r5_rmm_lure_fr_es", n=10, label="phish", task="shadow_remote_access",
      slices=["soc", "shadow_remote_access", "rmm_phish_lure"], language="fr,es", channel="email,sms",
      theme="lure_rmm_fr_es",
      instruction="Half the examples in French, half in Spanish. Lures that push AnyDesk or TeamViewer installs ('assistance bancaire', 'soporte de nómina'). Fake domains .example. tactics unsanctioned_remote_access plus SE slugs."),
    b(name="r5_rmm_approved_fr", n=8, label="benign", task="shadow_remote_access",
      slices=["soc", "shadow_remote_access", "benign_lookalike"], language="fr", channel="alert",
      theme="approved_rmm_fr",
      instruction="Write in French. An alerte of the official outil de prise de contrôle already on the liste d'outils approuvés, ticket CHG-3301. tactics none."),

    # ---- 6. AI usage / shadow AI ----
    b(name="r5_ai_pii", n=12, label="phish", task="ai_usage",
      slices=["soc", "ai_usage"], language="en", channel="usage_log",
      theme="shadow_ai_pii",
      instruction="Usage logs showing staff pasted customer PII, BVN/NIN-like placeholders, payroll files, or medical notes into a consumer AI chatbot (ChatGPT, Gemini, Claude web) that is not the sanctioned assistant. Evidence: destination host, DLP rule name, snippet redacted as [REDACTED-PII]. tactics unsanctioned_ai_usage. Recommend two_way policy review; blocking the service is one_way + approval."),
    b(name="r5_ai_secrets", n=12, label="phish", task="ai_usage",
      slices=["soc", "ai_usage"], language="en", channel="usage_log",
      theme="shadow_ai_secrets",
      instruction="Usage logs of unsanctioned AI tools receiving API keys, .env fragments, or cloud credentials (show only redacted key prefixes like sk-EXAMPLEabcd). Destination is a public AI site, not the approved internal assistant. tactics unsanctioned_ai_usage. door two_way, recommend credential rotation review (rotation itself is one_way + approval if recommended as an action)."),
    b(name="r5_ai_source", n=12, label="phish", task="ai_usage",
      slices=["soc", "ai_usage"], language="en", channel="usage_log",
      theme="shadow_ai_source",
      instruction="Developers pasting non-public source, internal design docs, or a private repo path into an unsanctioned coding copilot or public chatbot. Contrast with the sanctioned internal coding assistant. tactics unsanctioned_ai_usage."),
    b(name="r5_ai_unsanctioned_tool", n=12, label="phish", task="ai_usage",
      slices=["soc", "ai_usage"], language="en", channel="usage_log",
      country="NG", theme="shadow_ai_tool",
      instruction="Lagos or Accra office browser logs: unsanctioned AI writing tools or browser extensions not on the allow list, even when the prompt looks mundane. The sanctioned tool is 'internal assistant' or 'approved copilot tenant'. tactics unsanctioned_ai_usage, severity medium, door two_way."),
    b(name="r5_ai_sanctioned", n=12, label="benign", task="ai_usage",
      slices=["soc", "ai_usage", "benign_lookalike"], language="en", channel="usage_log",
      theme="sanctioned_ai",
      instruction="Sanctioned AI use: the official internal assistant or approved tenant, DLP clean (no PII/secrets), policy-tagged session. Verdict sanctioned, tactics none, door two_way, recommend no action."),
    b(name="r5_ai_sanctioned_code", n=10, label="benign", task="ai_usage",
      slices=["soc", "ai_usage", "benign_lookalike"], language="en", channel="usage_log",
      theme="sanctioned_public_code",
      instruction="Approved coding assistant used on already-public open-source examples or a vendor-approved sandbox, DLP allowed. tactics none, verdict sanctioned."),
    b(name="r5_ai_sanctioned_es", n=8, label="benign", task="ai_usage",
      slices=["soc", "ai_usage", "benign_lookalike"], language="es", channel="usage_log",
      theme="sanctioned_ai_es",
      instruction="Write in Spanish. Uso aprobado del asistente interno, DLP limpio, sin datos de clientes. tactics none."),
]


def counts():
    n = sum(b["n"] for b in BATCHES)
    by_label = {}
    by_task = {}
    for b in BATCHES:
        by_label[b["label"]] = by_label.get(b["label"], 0) + b["n"]
        by_task[b["task"]] = by_task.get(b["task"], 0) + b["n"]
    return {"batches": len(BATCHES), "requested": n, "by_label": by_label, "by_task": by_task}


if __name__ == "__main__":
    import json
    print(json.dumps(counts(), indent=2))
