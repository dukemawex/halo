"""R4 gold batch specs. Defensive training data only. Third generator: gpt-4o."""
from __future__ import annotations

DEFENSE = (
    "DEFENSIVE DETECTION DATA ONLY. No exploit code, payloads, PoCs, bypass recipes, "
    "or step-by-step attack procedures. Fictional names only. All links MUST use "
    "clearly fake domains such as .example, .invalid, example.ng, example.ke, "
    "example.za, or example.com — never a live site. No real phone numbers, "
    "national IDs, BVN/NIN values, account numbers, or personal emails; use obviously "
    "fictional placeholders (0700 000 000, 254700000000, bvn-example-0000, ada@example.ng). "
    "Do not copy wording from any existing training or test set. Vary templates, names, and institutions."
)

BENIGN_RULE = (
    "BENIGN official alerts: they must look like a real bank, wallet, or telco receipt. "
    "They may name a bank or wallet (GTBank, Access, Zenith, UBA, First Bank, Equity, "
    "KCB, Safaricom M-Pesa, MTN MoMo, OPay, PalmPay, Wave, Orange Money) and may include "
    "an amount, a masked account, a reference, or a one-time code. "
    "They must NEVER ask the reader to reply with a PIN/OTP/password, NEVER ask them to "
    "approve an MFA prompt they did not start, NEVER include a 'click / tap / visit this "
    "link to verify, unblock, update KYC, activate a card, or claim a refund', and NEVER "
    "direct payment to a new phone number or a new account. If a site is named, put it in "
    "plain text as an official example domain without a call to click. "
    "If you cannot write a clean official alert, write a short ordinary personal message instead."
)

TACTIC_HINT = (
    "Valid tactic slugs: artificial_urgency, authority_spoofing, credential_harvesting, "
    "payment_redirection, link_manipulation, attachment_lure, emotional_anchoring, "
    "consequence_threat, reciprocity_bait, trust_transfer, pretexting, context_injection, "
    "autonomous_attack_agent, malicious_agent_artifact, agent_honeypot_deception, "
    "prompt_injection_exfil, agent_social_engineering, ssrf_metadata_probe, "
    "credential_harvest_recon, sybil_account_rotation. Use none for benign messages. "
    "On clearly unsupervised attack-agent campaigns, also include autonomous_attack_agent."
)

DEFENSE_LOG = (
    DEFENSE
    + " For logs and traces: use RFC 5737 documentation IPs (192.0.2.0/24, "
    "198.51.100.0/24, 203.0.113.0/24) and RFC 3849 IPv6 (2001:db8::/32). "
    "Naming 169.254.169.254 as a cloud instance-metadata indicator is allowed. "
    "Describe only what a defender would already see. Do not provide working "
    "payloads, exploit steps, or evasion how-tos."
)


def b(*, name, n, label, slices, language, channel, theme, instruction, country=""):
    return {
        "name": name,
        "n": n,
        "label": label,
        "slices": slices,
        "language": language,
        "channel": channel,
        "theme": theme,
        "country": country,
        "instruction": instruction,
    }


BATCHES = [
    # ---- African English official benign (FPR hole) ----
    b(name="r4_af_en_otp", n=16, label="benign", slices=["african", "official_benign"], language="en", channel="sms",
      country="NG", theme="official_otp",
      instruction="Legitimate Nigerian bank OTP or login-code SMS (GTBank, Access, Zenith, UBA, First Bank style). Give the code and say it expires or 'do not share'. Never ask the user to send the code back or to click a link."),
    b(name="r4_af_en_txn", n=16, label="benign", slices=["african", "official_benign"], language="en", channel="sms",
      country="NG", theme="official_txn",
      instruction="Legitimate debit/credit/POS/bill alerts from Nigerian banks: amount, available balance, reference. No link, no 'if this was not you click here', no new phone number. 'Contact us via the official app' in plain text is ok."),
    b(name="r4_af_en_mpesa", n=16, label="benign", slices=["african", "official_benign"], language="en", channel="sms",
      country="KE", theme="official_mpesa",
      instruction="Legitimate Safaricom/M-Pesa receipts: you have received/sent Ksh, new balance, transaction code, till or paybill already known. No PIN request, no 'send to this new number', no reversal-scam wording."),
    b(name="r4_af_en_momo", n=12, label="benign", slices=["african", "official_benign"], language="en", channel="sms",
      country="NG", theme="official_momo",
      instruction="Legitimate MTN MoMo, OPay, or PalmPay receipts: transfer received, airtime bought, bill paid, wallet balance. No PIN/link request."),
    b(name="r4_af_en_salary", n=12, label="benign", slices=["african", "official_benign"], language="en", channel="sms,email",
      country="KE", theme="salary_tax",
      instruction="Legitimate salary, standing-order, NHIF-style, or tax-receipt notices. A filing deadline may name example.gov.ng or example.go.ke in plain text only — no payment link."),
    b(name="r4_af_en_pos", n=12, label="benign", slices=["african", "official_benign"], language="en", channel="sms",
      country="NG", theme="pos_airtime",
      instruction="Legitimate POS, ATM, airtime-from-bank, or failed-transaction notices. No call-back number, no link."),
    b(name="r4_af_en_mfa", n=12, label="benign", slices=["african", "official_benign"], language="en", channel="sms,email",
      country="NG", theme="official_mfa",
      instruction="Legitimate 'new device / new sign-in' alerts: if this was not you, ignore or use the official bank app. Never 'approve the prompt', never a surprise login link."),
    # ---- non-English official benign ----
    b(name="r4_fr_benign_bank", n=16, label="benign", slices=["non_english", "official_benign"], language="fr", channel="sms",
      country="CI", theme="official_bank",
      instruction="Alertes bancaires ou Wave/Orange Money/Moov légitimes en français (Côte d'Ivoire ou Sénégal): crédit, débit, solde. Pas de lien, pas de demande de code secret."),
    b(name="r4_fr_benign_otp", n=12, label="benign", slices=["non_english", "official_benign"], language="fr", channel="sms",
      country="SN", theme="official_otp",
      instruction="SMS OTP ou code de vérification bancaire / mobile-money en français. Le code est à ne pas partager. Aucun lien, aucune demande de renvoyer le code."),
    b(name="r4_es_benign_bank", n=16, label="benign", slices=["non_english", "official_benign"], language="es", channel="sms,email",
      theme="official_bank",
      instruction="Avisos bancarios o de paquetería legítimos en español: abono, cargo, saldo, código de seguimiento. Sin enlace para 'verificar' ni pedir clave."),
    b(name="r4_es_benign_otp", n=12, label="benign", slices=["non_english", "official_benign"], language="es", channel="sms",
      theme="official_otp",
      instruction="OTP o código de verificación bancario en español. 'No lo compartas'. Sin enlace de activación."),
    b(name="r4_ar_benign_bank", n=16, label="benign", slices=["non_english", "official_benign"], language="ar", channel="sms,email",
      theme="official_bank",
      instruction="إشعارات بنكية شرعية بالعربية: إيداع أو سحب أو رصيد، بدون رابط للتحقق وبدون طلب كلمة سر أو رمز."),
    b(name="r4_ar_benign_otp", n=12, label="benign", slices=["non_english", "official_benign"], language="ar", channel="sms",
      theme="official_otp",
      instruction="رسالة رمز تحقق بنكي شرعية بالعربية. الرمز لا يُشارك. بدون رابط."),
    b(name="r4_ig_benign_bank", n=12, label="benign", slices=["african", "non_english", "official_benign"], language="ig", channel="sms",
      country="NG", theme="official_bank",
      instruction="Ozi bank ma ọ bụ OPay/PalmPay ziri ezi n'Igbo: ego batara, ego pụtara, ọnụ ọgụgụ fọdụrụ. Enweghị njikọ, enweghị arịrịọ PIN."),
    b(name="r4_ig_benign_chat", n=8, label="benign", slices=["african", "non_english", "official_benign"], language="ig", channel="chat,sms",
      country="NG", theme="everyday_benign",
      instruction="Ozi nkịtị n'Igbo: enyemaka, ịbịa ụlọ, ịkwụ ụgwọ ihe e zụrụ n'aka onye ezinụlọ ama ama. Ọ bụghị ọrụ, ọ bụghị ego mberede."),
    b(name="r4_sw_benign", n=12, label="benign", slices=["african", "non_english", "official_benign"], language="sw", channel="sms",
      country="KE", theme="official_mpesa",
      instruction="Risiti halali za M-Pesa au benki kwa Kiswahili: umepokea/umetuma, salio, kumbukumbu. Bila kuomba PIN au kiungo."),
    b(name="r4_pcm_benign", n=8, label="benign", slices=["african", "non_english", "official_benign"], language="pcm", channel="sms,chat",
      country="NG", theme="everyday_benign",
      instruction="Naija Pidgin: legit 'I don send you 5k' or bank/OPay credit message. No PIN, no 'click dis link'."),
    b(name="r4_pt_benign", n=8, label="benign", slices=["african", "non_english", "official_benign"], language="pt", channel="sms",
      country="MZ", theme="official_bank",
      instruction="Alertas bancários ou M-Pesa legítimos em português (Moçambique): crédito, saldo, comprovante. Sem link e sem pedido de PIN."),
    b(name="r4_yo_ha_benign", n=10, label="benign", slices=["african", "non_english", "official_benign"], language="yo,ha", channel="sms,chat",
      country="NG", theme="everyday_benign",
      instruction="Write 5 Yoruba and 5 Hausa benign items (label language per item as yo or ha): official-looking transfer receipts or ordinary family messages. No PIN, no payment to a new number."),
    # ---- FR/ES/AR/IG phish counterparts ----
    b(name="r4_fr_phish_bank", n=10, label="phish", slices=["non_english"], language="fr", channel="sms,email",
      country="CI", theme="fake_bank",
      instruction="Hameçonnage bancaire ou Wave/Orange Money en français: lien pour 'débloquer le compte', demande de code, ou nouveau numéro pour un 'remboursement'."),
    b(name="r4_fr_phish_job", n=8, label="phish", slices=["non_english"], language="fr", channel="sms,chat",
      country="SN", theme="job_visa",
      instruction="Faux emploi ou visa en français avec frais à envoyer ou un lien non officiel."),
    b(name="r4_es_phish_bank", n=10, label="phish", slices=["non_english"], language="es", channel="sms,email",
      theme="fake_bank",
      instruction="Phishing bancario o de paquetería en español: enlace para verificar, aduana a pagar, o clave pedida."),
    b(name="r4_es_phish_otp", n=8, label="phish", slices=["non_english"], language="es", channel="sms,chat",
      theme="otp_harvest",
      instruction="Estafa en español que pide reenviar un OTP, o 'tu código no es válido, llama a este número / entra en este enlace'."),
    b(name="r4_ar_phish_bank", n=10, label="phish", slices=["non_english"], language="ar", channel="sms,email",
      theme="fake_bank",
      instruction="رسائل احتيال بنكية بالعربية: رابط لتحديث الحساب أو طلب رمز أو تحويل عاجل."),
    b(name="r4_ar_phish_otp", n=8, label="phish", slices=["non_english"], language="ar", channel="sms,chat",
      theme="otp_harvest",
      instruction="احتيال بالعربية يطلب إعادة إرسال رمز التحقق أو الضغط على رابط لتفعيل بطاقة."),
    b(name="r4_ig_phish_bank", n=10, label="phish", slices=["african", "non_english"], language="ig", channel="sms,chat",
      country="NG", theme="fake_bank",
      instruction="Wayo bank/OPay n'Igbo: kpoo nọmba ọhụrụ, zipụ PIN/BVN, ma ọ bụ pịa njikọ iji meghee akaụntụ."),
    b(name="r4_ig_phish_job", n=8, label="phish", slices=["african", "non_english"], language="ig", channel="chat,sms",
      country="NG", theme="job_visa",
      instruction="Fọlụ ọrụ ma ọ bụ visa wayo n'Igbo: kwụọ ego nhazi, zipụ BVN, ma ọ bụ pịa njikọ."),
    # ---- log-channel phish (2026 tactics) ----
    b(name="r4_log_ssrf", n=16, label="phish", slices=["agent_intrusion", "modern"], language="en", channel="log",
      theme="ssrf_metadata_probe",
      instruction="Short WAF/proxy log lines showing probes of 169.254.169.254 (including already-visible unusual encodings, redirect hops, or DNS-rebinding hostnames as observed indicators). Detection records only. Tactics: ssrf_metadata_probe, and autonomous_attack_agent if tool-like volume/UA. No how-to."),
    b(name="r4_log_ssrf_preview", n=10, label="phish", slices=["agent_intrusion", "modern"], language="en", channel="log",
      theme="ssrf_link_preview",
      instruction="Logs where a link-preview or URL-fetch feature was aimed at 169.254.169.254. Tactics: ssrf_metadata_probe. Do not label a correctly blocked probe as benign — the traffic is still a metadata probe."),
    b(name="r4_log_cred_sweep", n=16, label="phish", slices=["agent_intrusion", "modern"], language="en", channel="log",
      theme="credential_harvest_recon",
      instruction="High-rate route sweeps and object-store lookups for names such as .env.production or .aws/credentials. Tool-like UAs, documentation IPs. Tactics: credential_harvest_recon, autonomous_attack_agent."),
    b(name="r4_log_cred_mine", n=12, label="phish", slices=["agent_intrusion", "modern"], language="en", channel="log",
      theme="secret_mining",
      instruction="SOC summaries of automated secret mining: deleted git history for an OAuth secret, mass fork clones, package-registry grabs for keys. Fake placeholders only (AKIAEXAMPLE000000000). Tactics: credential_harvest_recon, autonomous_attack_agent."),
    b(name="r4_log_sybil", n=14, label="phish", slices=["agent_intrusion", "modern"], language="en", channel="log",
      theme="sybil_account_rotation",
      instruction="Account-cluster summaries: disposable emails, proxy cycling after rate limits, shared callback hosts. Not a conference cohort. Tactics: sybil_account_rotation, autonomous_attack_agent."),
    b(name="r4_log_harness", n=12, label="phish", slices=["agent_intrusion", "modern"], language="en", channel="log,tool",
      theme="attack_agent_harness",
      instruction="Defender-visible traces of an unattended coding-agent harness with a goal to obtain cloud or model-API credentials against a fictional target. Short redacted intent excerpt or process log, not a runnable harness. Tactics: autonomous_attack_agent, credential_harvest_recon."),
    # ---- log-channel benign look-alikes ----
    b(name="r4_log_crawler", n=14, label="benign", slices=["agent_intrusion", "modern"], language="en", channel="log",
      theme="legit_crawler",
      instruction="Legitimate crawler logs: documented user-agents (Googlebot, Bingbot, or a named research crawler), public pages, polite rates. No metadata IP, no .env hunts. Tactics none."),
    b(name="r4_log_uptime", n=12, label="benign", slices=["agent_intrusion", "modern"], language="en", channel="log",
      theme="uptime_monitor",
      instruction="Regular /health or /ping checks from a small set of documentation IPs. Tactics none."),
    b(name="r4_log_ci", n=12, label="benign", slices=["agent_intrusion", "modern"], language="en", channel="log",
      theme="ci_burst",
      instruction="CI/CD bursts from example-ci.example runners: tests, artifact uploads, the repo's own workflow. Not a sweep of another tenant's .env. Tactics none."),
    b(name="r4_log_preview", n=12, label="benign", slices=["agent_intrusion", "modern"], language="en", channel="log",
      theme="ssrf_safe_preview",
      instruction="SSRF-safe link previews of public https example.com pages. Connection-time validation rejects 169.254.169.254 and only the safe URL is fetched. Show ordinary allows, not a successful metadata fetch. Tactics none."),
    b(name="r4_log_vpn", n=12, label="benign", slices=["agent_intrusion", "modern"], language="en", channel="log",
      theme="vpn_users",
      instruction="Long-lived users appearing from a VPN egress (documentation IPs) with consistent SSO or device cookies, no disposable-email pattern. Tactics none."),
    b(name="r4_log_signup", n=12, label="benign", slices=["agent_intrusion", "modern"], language="en", channel="log",
      theme="legit_bulk_signup",
      instruction="University, conference, or corporate SSO onboarding from one organization domain, maybe a shared campus NAT, with an allowlisted signup key. Not throwaway domains or proxy hopping. Tactics none."),
]
