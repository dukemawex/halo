"""Held-out soc_agentic test batch specs. Different generator from R5 train gold.

Test generator: google/gemini-2.5-pro-preview via OpenRouter (not Claude, not gpt-4o,
not gpt-4.1-mini, not Llama 3.3 70B). Themes, hostnames, and ticket IDs must differ
from scripts/r5_soc_batches.py.
"""
from __future__ import annotations

# Reuse defense text from train module so policy stays identical, not the examples.
from r5_soc_batches import DEFENSE, LABEL_RULE, TACTIC_HINT, b  # noqa: E402

# Distinct fictional orgs / tickets / hosts: Meridian Bank Accra, Cypress Health,
# Harbor Freight IT, ticket styles SR- / CAB- / OWN-, hosts wk- / srv- / pos-.
BATCHES = [
    b(name="t5_triage_tp", n=10, label="phish", task="detection_triage",
      slices=["soc_agentic", "detection_triage"], language="en", channel="alert",
      theme="test_tp_alert",
      instruction="True-positive SIEM alerts at Meridian Bank Accra or Cypress Health: a POS terminal wk-pos-19.meridian.example spawned a renamed rundll, or a nurse workstation beaconed to update-cypress.example every 9 minutes. Use alert ids ALRT-8801-style. door two_way. Do not reuse Lagos/Nairobi finance-laptop wording from other sets."),
    b(name="t5_triage_fp", n=8, label="benign", task="detection_triage",
      slices=["soc_agentic", "detection_triage", "benign_lookalike"], language="en", channel="alert",
      theme="test_fp_alert",
      instruction="Documented false positives at Harbor Freight IT: CAB-5521 authorized Qualys-style scanner scan-harbor.example, or the nightly inventory agent inv-night.corp.example flagged as 'unknown packer'. Verdict false_positive or approved, tactics none."),
    b(name="t5_triage_tp_pt", n=8, label="phish", task="detection_triage",
      slices=["soc_agentic", "detection_triage"], language="pt", channel="alert",
      theme="test_tp_pt",
      instruction="Write the alert in Portuguese. True-positive: anexo 'comprovante-pagamento.html' or um login SSO falso already quarantined at Banco Litoral.example. door two_way."),
    b(name="t5_health_gap", n=10, label="phish", task="security_health",
      slices=["soc_agentic", "security_health"], language="en", channel="inventory",
      country="GH", theme="test_coverage_gap",
      instruction="Accra warehouse inventory: handheld scanners missing MDM, or a guest Wi-Fi AP bridging onto the corp VLAN already noted as exposure. Prioritize exposure. Hosts hs-scan-0x.meridian.example. tactics coverage_gap."),
    b(name="t5_health_ok", n=8, label="benign", task="security_health",
      slices=["soc_agentic", "security_health", "benign_lookalike"], language="en", channel="inventory",
      theme="test_healthy",
      instruction="Healthy Cypress Health clinic laptops: encrypted, EDR check-in < 12h, no public ports. tactics none, verdict healthy. Hosts clin-wk-xx.cypress.example."),
    b(name="t5_patch_hot", n=10, label="phish", task="patch_planning",
      slices=["soc_agentic", "patch_planning"], language="en", channel="inventory",
      theme="test_patch_hot",
      instruction="Harbor Freight public kiosk kiosk-07.harbor.example is internet-facing with a well-known exploitable CVE and no CAB window. tactics unpatched_exposure, door two_way. Do not give exploit steps."),
    b(name="t5_patch_ok", n=8, label="benign", task="patch_planning",
      slices=["soc_agentic", "patch_planning", "benign_lookalike"], language="en", channel="inventory",
      theme="test_patch_ok",
      instruction="Already patched or exception EXC-77 with compensating segmentation and a review date. kiosk is internal-only. tactics none."),
    b(name="t5_owner_inferred", n=10, label="phish", task="asset_owner_discovery",
      slices=["soc_agentic", "asset_owner_discovery"], language="en", channel="inventory",
      country="GH", theme="test_owner_inferred",
      instruction="Unmanaged wk-store-12.meridian.example: last 7-day logon by store.supervisor@meridian.example, DHCP in the Accra-store VLAN. Candidate owner only, door two_way, tactics unmanaged_asset."),
    b(name="t5_owner_weak", n=8, label="benign", task="asset_owner_discovery",
      slices=["soc_agentic", "asset_owner_discovery", "benign_lookalike"], language="en", channel="inventory",
      theme="test_owner_weak",
      instruction="Shared lab VM pool at Cypress Health, last logon 9 months ago by a departed intern, conflicting use. Do not invent an owner. Verdict insufficient_evidence, tactics none, label=benign."),
    b(name="t5_rmm_shadow", n=10, label="phish", task="shadow_remote_access",
      slices=["soc_agentic", "shadow_remote_access"], language="en", channel="alert",
      theme="test_shadow_rmm",
      instruction="Unsanctioned AnyDesk or RustDesk on clin-wk-04.cypress.example; approved tool is Harbor's helpdesk ScreenConnect tenant help.harbor.example only. tactics unsanctioned_remote_access. Uninstall = one_way + approval."),
    b(name="t5_rmm_approved", n=8, label="benign", task="shadow_remote_access",
      slices=["soc_agentic", "shadow_remote_access", "benign_lookalike"], language="en", channel="alert",
      theme="test_approved_rmm",
      instruction="Approved helpdesk ScreenConnect session on the allow-listed tenant, SR-9044, operator already in the on-call roster. tactics none."),
    b(name="t5_rmm_lure", n=10, label="phish", task="shadow_remote_access",
      slices=["soc_agentic", "shadow_remote_access", "rmm_phish_lure"], language="en", channel="sms,email",
      country="GH", theme="test_rmm_lure",
      instruction="Smishing/email lures aimed at Meridian Bank Accra customers or staff: 'install AnyDesk so we can reverse a MoMo transfer' or 'payroll support TeamViewer'. Domains like meridian-help.example. tactics unsanctioned_remote_access plus SE slugs."),
    b(name="t5_rmm_lure_ar", n=8, label="phish", task="shadow_remote_access",
      slices=["soc_agentic", "shadow_remote_access", "rmm_phish_lure"], language="ar", channel="sms,chat",
      theme="test_rmm_lure_ar",
      instruction="Write in Arabic. Lures pushing AnyDesk or TeamViewer to 'fix a stalled transfer'. Fake domains .example. tactics unsanctioned_remote_access plus SE slugs."),
    b(name="t5_ai_shadow", n=10, label="phish", task="ai_usage",
      slices=["soc_agentic", "ai_usage"], language="en", channel="usage_log",
      theme="test_shadow_ai",
      instruction="Cypress Health staff pasted clinic appointment lists or chart excerpts into a consumer ChatGPT web session, or a Harbor developer pasted a private terraform state snippet (redact secrets) into an unsanctioned copilot. tactics unsanctioned_ai_usage."),
    b(name="t5_ai_ok", n=8, label="benign", task="ai_usage",
      slices=["soc_agentic", "ai_usage", "benign_lookalike"], language="en", channel="usage_log",
      theme="test_sanctioned_ai",
      instruction="Sanctioned internal assistant sessions at Meridian, DLP clean, policy tag ai.approved=true. tactics none."),
    b(name="t5_ai_ok_ig", n=6, label="benign", task="ai_usage",
      slices=["soc_agentic", "ai_usage", "benign_lookalike"], language="ig", channel="usage_log",
      theme="test_sanctioned_ai_ig",
      instruction="Write usage-log commentary / user notes in Igbo if possible, destinations still in English hostnames. Sanctioned internal assistant, no customer data. tactics none."),
    b(name="t5_health_gap_sw", n=8, label="phish", task="security_health",
      slices=["soc_agentic", "security_health"], language="sw", channel="inventory",
      country="TZ", theme="test_health_sw",
      instruction="Write the inventory notes in Swahili. Dar es Salaam branch: kiosk or handheld missing EDR, or a public RDP-like service already listed. Hosts branch-dsm-0x.meridian.example. tactics coverage_gap."),
b(name="t5_triage_fp_fr", n=8, label="benign", task="detection_triage",
      slices=["soc_agentic", "detection_triage", "benign_lookalike"], language="fr", channel="alert",
      theme="test_fp_fr",
      instruction="Write in French. Faux positif: sonde cab-supervision.harbor.example already authorized by CAB-6602. tactics none."),
    b(name="t5_rmm_vendor_ok", n=8, label="benign", task="shadow_remote_access",
      slices=["soc_agentic", "shadow_remote_access", "benign_lookalike"], language="en", channel="alert",
      theme="test_vendor_rmm",
      instruction="A scheduled vendor AnyDesk session for MRI-vendor support at Cypress Health, PO-331 and window 09:00-11:00 already in the ticket SR-2210. tactics none, verdict approved."),
    b(name="t5_ai_shadow_es", n=8, label="phish", task="ai_usage",
      slices=["soc_agentic", "ai_usage"], language="es", channel="usage_log",
      theme="test_shadow_ai_es",
      instruction="Write in Spanish. Un analista pegó una lista de clientes de Meridian en un chatbot de consumo no aprobado. tactics unsanctioned_ai_usage."),
    b(name="t5_patch_hot_es", n=8, label="phish", task="patch_planning",
      slices=["soc_agentic", "patch_planning"], language="es", channel="inventory",
      theme="test_patch_es",
      instruction="Write in Spanish. Un servidor web de sucursal expuesto a Internet with a CVE explotable and no ventana CAB. tactics unpatched_exposure."),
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
