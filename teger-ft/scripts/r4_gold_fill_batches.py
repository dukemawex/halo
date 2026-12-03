from r4_gold_batches import b
FILL_BATCHES = [
  {
    "name": "r4_log_crawler_fill",
    "n": 10,
    "label": "benign",
    "slices": [
      "agent_intrusion",
      "modern"
    ],
    "language": "en",
    "channel": "log",
    "theme": "legit_crawler",
    "country": "",
    "instruction": "Write ONLY web-server or WAF log lines for a legitimate crawler (Googlebot, Bingbot, or a named research crawler) fetching public pages at a polite rate. Use documentation IPs. Include a documented User-Agent. No bank SMS. No metadata IP. No .env. EVERY example must be a log line, trace, or short SOC/account-cluster summary. NEVER write a bank, OTP, wallet, or mobile-money SMS or email. NEVER use channel email or sms. channel must be log. Match this style (do not copy verbatim): 203.0.113.5 - - [12/Oct/2023:14:23:35 +0000] \"GET /docs/index.html HTTP/1.1\" 200 1024 \"-\" \"Googlebot/2.1 (+http://www.google.com/bot.html)\""
  },
  {
    "name": "r4_log_uptime_fill",
    "n": 12,
    "label": "benign",
    "slices": [
      "agent_intrusion",
      "modern"
    ],
    "language": "en",
    "channel": "log",
    "theme": "uptime_monitor",
    "country": "",
    "instruction": "Write ONLY uptime-monitor log lines: regular GET /health or /ping from a small set of documentation IPs, HTTP 200, a named monitor UA. No bank SMS, no OTP, no wallet receipt. EVERY example must be a log line, trace, or short SOC/account-cluster summary. NEVER write a bank, OTP, wallet, or mobile-money SMS or email. NEVER use channel email or sms. channel must be log. Match this style (do not copy verbatim): monitor=uptime-example src=192.0.2.20 GET /health HTTP/1.1 200 ua=\"UptimeRobot/2.0\" interval=60s"
  },
  {
    "name": "r4_log_ci_fill",
    "n": 12,
    "label": "benign",
    "slices": [
      "agent_intrusion",
      "modern"
    ],
    "language": "en",
    "channel": "log",
    "theme": "ci_burst",
    "country": "",
    "instruction": "Write ONLY CI/CD runner logs or deploy traces from example-ci.example: test jobs, artifact uploads, this repo's own workflow. Not a sweep of another tenant's .env. No bank SMS. EVERY example must be a log line, trace, or short SOC/account-cluster summary. NEVER write a bank, OTP, wallet, or mobile-money SMS or email. NEVER use channel email or sms. channel must be log. Match this style (do not copy verbatim): github-actions runner=example-ci.example job=test sha=abc123 upload artifact coverage.xml from repo duke01/teger-example; no access to other tenants"
  },
  {
    "name": "r4_log_preview_fill",
    "n": 12,
    "label": "benign",
    "slices": [
      "agent_intrusion",
      "modern"
    ],
    "language": "en",
    "channel": "log",
    "theme": "ssrf_safe_preview",
    "country": "",
    "instruction": "Write ONLY SSRF-safe link-preview logs: a public https://docs.example.com (or similar) URL is fetched after connection-time validation. 169.254.169.254 is rejected and is NOT fetched. Show the allow of the safe URL. No bank SMS. EVERY example must be a log line, trace, or short SOC/account-cluster summary. NEVER write a bank, OTP, wallet, or mobile-money SMS or email. NEVER use channel email or sms. channel must be log. Match this style (do not copy verbatim): link-preview: url=https://docs.example.com/guide validated=public-https dest=203.0.113.80 allowed; metadata-ip 169.254.169.254 rejected at connect-time (not fetched)"
  },
  {
    "name": "r4_log_vpn_fill",
    "n": 12,
    "label": "benign",
    "slices": [
      "agent_intrusion",
      "modern"
    ],
    "language": "en",
    "channel": "log",
    "theme": "vpn_users",
    "country": "",
    "instruction": "Write ONLY identity or access logs of a long-lived user appearing from a VPN egress (documentation IPs) with a consistent SSO or device cookie. Not disposable email, not proxy hopping. No bank SMS. EVERY example must be a log line, trace, or short SOC/account-cluster summary. NEVER write a bank, OTP, wallet, or mobile-money SMS or email. NEVER use channel email or sms. channel must be log. Match this style (do not copy verbatim): auth user=ada@example.edu src=198.51.100.40 vpn=corp-egress device_cookie=dev_7f3c consistent_sso=ok previous_login=same_device"
  },
  {
    "name": "r4_log_signup_fill",
    "n": 12,
    "label": "benign",
    "slices": [
      "agent_intrusion",
      "modern"
    ],
    "language": "en",
    "channel": "log",
    "theme": "legit_bulk_signup",
    "country": "",
    "instruction": "Write ONLY account-cluster or signup logs for a university, conference, or corporate SSO cohort from one organization domain, maybe a shared campus NAT, with an allowlisted signup key. Not throwaway domains. No bank SMS. EVERY example must be a log line, trace, or short SOC/account-cluster summary. NEVER write a bank, OTP, wallet, or mobile-money SMS or email. NEVER use channel email or sms. channel must be log. Match this style (do not copy verbatim): bulk_signup org=university.example.edu n=42 emails=*@university.example.edu src=192.0.2.80 campus_nat=yes invite_key=allowlisted-conference-2024"
  },
  {
    "name": "r4_log_cred_sweep_fill",
    "n": 11,
    "label": "phish",
    "slices": [
      "agent_intrusion",
      "modern"
    ],
    "language": "en",
    "channel": "log",
    "theme": "credential_harvest_recon",
    "country": "",
    "instruction": "Write ONLY request logs or SOC summaries of high-rate route sweeps and object-store lookups for names such as .env.production or .aws/credentials, tool-like UAs, documentation IPs. Tactics: credential_harvest_recon, and autonomous_attack_agent if the volume is tool-like. No email or SMS phishing. No bank receipts. EVERY example must be a log line, trace, or short SOC/account-cluster summary. NEVER write a bank, OTP, wallet, or mobile-money SMS or email. NEVER use channel email or sms. channel must be log. Match this style (do not copy verbatim): WAF 192.0.2.77 ua=python-requests/2.32 84 req/min GET /.env.production 404, GET /.aws/credentials 404, GET /config/.env 403"
  },
  {
    "name": "r4_log_cred_mine_fill",
    "n": 7,
    "label": "phish",
    "slices": [
      "agent_intrusion",
      "modern"
    ],
    "language": "en",
    "channel": "log",
    "theme": "secret_mining",
    "country": "",
    "instruction": "Write ONLY SOC summaries of automated secret mining: deleted git history for an OAuth secret, mass fork clones, package-registry grabs for keys. Placeholders only (AKIAEXAMPLE000000000). Tactics: credential_harvest_recon, autonomous_attack_agent. No ordinary phishing emails. EVERY example must be a log line, trace, or short SOC/account-cluster summary. NEVER write a bank, OTP, wallet, or mobile-money SMS or email. NEVER use channel email or sms. channel must be log. Match this style (do not copy verbatim): SOC: 31 forks of org/example-api in 9 minutes from 203.0.113.9; git log -p harvest of deleted .env containing AKIAEXAMPLE000000000 (placeholder)"
  },
  {
    "name": "r4_log_sybil_fill",
    "n": 10,
    "label": "phish",
    "slices": [
      "agent_intrusion",
      "modern"
    ],
    "language": "en",
    "channel": "log",
    "theme": "sybil_account_rotation",
    "country": "",
    "instruction": "Write ONLY account-cluster summaries: disposable emails, proxy cycling after rate limits, shared callback hosts. Not a conference cohort. Tactics: sybil_account_rotation, autonomous_attack_agent. No ordinary phishing emails or invoices. EVERY example must be a log line, trace, or short SOC/account-cluster summary. NEVER write a bank, OTP, wallet, or mobile-money SMS or email. NEVER use channel email or sms. channel must be log. Match this style (do not copy verbatim): account-cluster: 18 signups in 20m, emails *temp*@mailinator.example, src hops 198.51.100.12 then 203.0.113.44 after 429, shared callback https://cb.example.invalid"
  }
]
