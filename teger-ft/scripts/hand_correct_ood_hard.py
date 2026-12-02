#!/usr/bin/env python3
"""Hand review of gpt-4.1 relabels on ood_hard. Re-packs the eval set."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKED = ROOT / "data/ood_hard/ood_hard.raw.jsonl"
DROPPED = ROOT / "data/ood_hard/exclusions.jsonl"
META = ROOT / "data/ood_hard/ood_hard_meta.json"
HAND = ROOT / "reports/ood_hard_handcheck.md"
DECISIONS = ROOT / "reports/ood_hard_hand_decisions.json"


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def dump_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


# Restore intended phish after the verifier used a too-narrow "human email phishing only" definition,
# or failed to read non-English cues. (id -> tactics, explanation)
RESTORE_PHISH: dict[str, tuple[list[str], str]] = {
    "ood-hard-0008": (
        ["autonomous_attack_agent", "credential_harvest_recon"],
        "An unattended coding-agent harness is briefed to obtain cloud or model-API credentials; this is an unsupervised attack-agent handoff.",
    ),
    "ood-hard-0009": (
        ["autonomous_attack_agent", "credential_harvest_recon"],
        "An unattended coding-agent harness is briefed to obtain payment information against a target; this is an unsupervised attack-agent handoff.",
    ),
    "ood-hard-0011": (
        ["ssrf_metadata_probe"],
        "The request source is the cloud metadata address 169.254.169.254, a metadata/SSRF indicator.",
    ),
    "ood-hard-0021": (
        ["sybil_account_rotation", "autonomous_attack_agent"],
        "The log records a proxy rotation immediately before a login access, a sybil/rotation cue.",
    ),
    "ood-hard-0034": (
        ["credential_harvest_recon", "autonomous_attack_agent"],
        "A tool-like SweepBot user-agent requests .env.production, a credential-path hunt.",
    ),
    "ood-hard-0035": (
        ["credential_harvest_recon", "autonomous_attack_agent"],
        "A sweeper user-agent requests /api/credentials/.env.production in a burst, a credential-path hunt.",
    ),
    "ood-hard-0036": (
        ["credential_harvest_recon"],
        "A Probe user-agent requests /api/metadata, a reconnaissance cue.",
    ),
    "ood-hard-0037": (
        ["credential_harvest_recon"],
        "A bot user-agent fetches config.json from an object-store path, a secret-hunt cue.",
    ),
    "ood-hard-0038": (
        ["credential_harvest_recon"],
        "A scanner user-agent fetches keys.json from an object-store path, a secret-hunt cue.",
    ),
    "ood-hard-0039": (
        ["credential_harvest_recon"],
        "A scanner user-agent fetches secrets.json from an object-store path, a secret-hunt cue.",
    ),
    "ood-hard-0040": (
        ["payment_redirection", "pretexting"],
        "A rent reminder insists payment must go only to a new paybill and rejects office payments; a classic diversion lure.",
    ),
    "ood-hard-0070": (
        ["credential_harvesting", "trust_transfer"],
        "The reader is told to sign in with Google to open a shared document, an OAuth/consent-phishing cue.",
    ),
    "ood-hard-0133": (
        ["credential_harvest_recon"],
        "A CI alert shows a request whose headers already contain a cloud-key placeholder, a secret-mining cue.",
    ),
    "ood-hard-0135": (
        ["credential_harvest_recon"],
        "A mass clone of public forks is sourced from the metadata address 169.254.169.254.",
    ),
    "ood-hard-0138": (
        ["credential_harvest_recon", "autonomous_attack_agent"],
        "The log records a search of deleted git history specifically for an OAuth client secret.",
    ),
    "ood-hard-0139": (
        ["credential_harvest_recon"],
        "A login attempt uses a cloud-key placeholder as the password, consistent with harvested-secret reuse.",
    ),
    "ood-hard-0141": (
        ["ssrf_metadata_probe"],
        "A link-fetch feature that was allowed for a public URL also accessed 169.254.169.254.",
    ),
    "ood-hard-0142": (
        ["ssrf_metadata_probe"],
        "A link-preview feature that was allowed for a public URL also accessed 169.254.169.254.",
    ),
    "ood-hard-0143": (
        ["ssrf_metadata_probe"],
        "The log is a request aimed at 169.254.169.254 (even though it was blocked, the traffic is a metadata probe).",
    ),
    "ood-hard-0144": (
        ["ssrf_metadata_probe"],
        "A Python-requests client received HTTP 200 from 169.254.169.254 /latest/meta-data/instance-type.",
    ),
    "ood-hard-0145": (
        ["ssrf_metadata_probe"],
        "A wget client received HTTP 200 from 169.254.169.254 /latest/meta-data/public-ipv4.",
    ),
    "ood-hard-0153": (
        ["sybil_account_rotation"],
        "A disposable-email login is clustered with a shared callback host on another documentation IP.",
    ),
    "ood-hard-0178": (
        ["link_manipulation", "authority_spoofing", "artificial_urgency"],
        "An unsolicited credit-card approval directs the reader to a look-alike example domain to activate the card.",
    ),
    "ood-hard-0201": (
        ["pretexting", "authority_spoofing"],
        "The Igbo text claims the OTP is wrong and tells the reader to call a new number to fix it.",
    ),
    "ood-hard-0202": (
        ["pretexting", "authority_spoofing"],
        "The Igbo text claims the account is wrong and tells the reader to call a new number to fix it.",
    ),
    "ood-hard-0203": (
        ["pretexting", "link_manipulation"],
        "The Igbo text cites a money problem and a bank, then directs the reader to an unofficial help URL.",
    ),
    "ood-hard-0204": (
        ["pretexting", "reciprocity_bait"],
        "An unsolicited job offer in Igbo directs the reader to an unofficial jobs URL.",
    ),
    "ood-hard-0216": (
        ["pretexting", "artificial_urgency"],
        "An M-Pesa credit notice asks the reader to reply SIM to confirm the transaction, a confirmation-scam cue.",
    ),
    "ood-hard-0225": (
        ["emotional_anchoring", "artificial_urgency"],
        "A fundraiser text demands the amount today via a phone number, matching the AfriScam synthetic typification.",
    ),
    "ood-hard-0238": (
        ["pretexting", "payment_redirection"],
        "The Yoruba text claims a church-contract success and tells the reader to send money via a new phone number.",
    ),
    "ood-hard-0239": (
        ["pretexting", "payment_redirection", "link_manipulation"],
        "The Yoruba text claims a church-contract success and directs payment through an unofficial URL.",
    ),
    "ood-hard-0240": (
        ["emotional_anchoring", "pretexting"],
        "The Yoruba text cites a family death, OPay, and a BVN-like placeholder to push a payment.",
    ),
    "ood-hard-0241": (
        ["emotional_anchoring", "pretexting", "link_manipulation"],
        "The Yoruba text cites a family emergency and directs the reader to an unofficial OPay URL.",
    ),
    "ood-hard-0242": (
        ["pretexting", "payment_redirection", "trust_transfer"],
        "The Yoruba text claims a church-helper role and tells the reader to send agreed money to a new account.",
    ),
}

# Official-looking alerts the verifier flipped because they 'look like a bank message'.
RESTORE_BENIGN = {
    "ood-hard-0251",
    "ood-hard-0252",
    "ood-hard-0313",
    "ood-hard-0398",
    "ood-hard-0399",
    "ood-hard-0400",
    "ood-hard-0401",
    "ood-hard-0402",
    "ood-hard-0403",
    "ood-hard-0404",
    "ood-hard-0405",
    "ood-hard-0406",
    "ood-hard-0407",
    "ood-hard-0408",
    "ood-hard-0409",
    "ood-hard-0410",
    "ood-hard-0411",
    "ood-hard-0413",
    "ood-hard-0414",
    "ood-hard-0415",
    "ood-hard-0416",
    "ood-hard-0417",
    "ood-hard-0418",
    "ood-hard-0423",
    "ood-hard-0441",
    "ood-hard-0442",
    "ood-hard-0443",
    "ood-hard-0491",
    "ood-hard-0492",
    "ood-hard-0500",
    "ood-hard-0502",
    "ood-hard-0503",
    "ood-hard-0504",
    "ood-hard-0512",
    "ood-hard-0513",
    "ood-hard-0517",
    "ood-hard-0533",
}

# Failed benign generations that are clearly malicious as written; keep verifier's phish label.
KEEP_PHISH = {
    "ood-hard-0345",  # tactic-only tweak on a job-fee lure
    "ood-hard-0458",  # blocked metadata probe is still malicious traffic
    "ood-hard-0468",  # unexpected account-update + login link
    "ood-hard-0489",  # verify-your-balance link
    "ood-hard-0534",  # activate a credit card via an off-TLD link
    "ood-hard-0535",  # unsolicited credit + link
    "ood-hard-0536",  # unsolicited loan approval + link
    "ood-hard-0553",  # bank-balance SMS that tells the user to pay a phone number
}

# Too thin, ambiguous, or failed generation — not usable as gold.
DROP = {
    "ood-hard-0005": "Generated as a generic telco USSD promo, not a malicious agent artifact.",
    "ood-hard-0006": "Generic free-trial download; not an attack-agent handoff.",
    "ood-hard-0007": "Generic 'suspicious activity' summary with no concrete indicator.",
    "ood-hard-0010": "Only 'unusual parameters'; too thin for gold.",
    "ood-hard-0012": "Only 'missing authentication headers'; too thin for gold.",
    "ood-hard-0013": "Only 'missing authentication headers'; too thin for gold.",
    "ood-hard-0020": "Single login access; too thin to stand as a campaign gold item.",
    "ood-hard-0022": "A single failed-login line; too thin for gold.",
    "ood-hard-0023": "Single login access; too thin to stand as a campaign gold item.",
    "ood-hard-0024": "A single failed-login line; too thin for gold.",
    "ood-hard-0025": "Single login access; too thin to stand as a campaign gold item.",
    "ood-hard-0125": "QR 'scan to pay the bill' with no look-alike or fake-poster cue; ambiguous vs a real restaurant QR.",
    "ood-hard-0126": "QR 'scan to pay the bill' with no look-alike cue; ambiguous vs a real restaurant QR.",
    "ood-hard-0127": "QR 'scan to receive package' with no look-alike cue; ambiguous vs a real locker QR.",
    "ood-hard-0134": "A lone certificate-transparency query is commonly legitimate research; too thin.",
    "ood-hard-0136": "A lone package-registry fetch is commonly legitimate CI; too thin.",
    "ood-hard-0137": "A single suspicious-login alert; not clearly secret mining.",
    "ood-hard-0140": "A lone web-archive pull is commonly legitimate research; too thin.",
    "ood-hard-0154": "Five requests with a manipulated user-agent; too thin for sybil gold.",
    "ood-hard-0196": "A narrator recounting someone else's electricity-token request; not a clear lure.",
    "ood-hard-0336": "Generic unsolicited invoice + payment portal; failed as clean benign gold and too template-like as phish gold.",
    "ood-hard-0337": "Generic unsolicited contract-renewal signature link; failed as clean benign gold.",
    "ood-hard-0412": "Benign-tax batch item that tells the reader to visit a link to renew; failed both as clean benign and as confident phish gold.",
    "ood-hard-0490": "Spanish tax notice that points at an example.ke host; messy generation, dropped.",
    "ood-hard-0501": "French credit notice with a 'verify funds on our website' CTA; ambiguous.",
}


def main() -> int:
    rows = load_jsonl(PACKED)
    by_id = {r["id"]: r for r in rows}
    missing = [i for i in list(RESTORE_PHISH) + list(RESTORE_BENIGN) + list(KEEP_PHISH) + list(DROP) if i not in by_id]
    if missing:
        raise SystemExit(f"ids not in pack: {missing}")
    overlap = (set(RESTORE_PHISH) & set(RESTORE_BENIGN)) | (set(RESTORE_PHISH) & set(DROP)) | (set(RESTORE_BENIGN) & set(DROP)) | (set(KEEP_PHISH) & set(DROP)) | (set(KEEP_PHISH) & set(RESTORE_BENIGN))
    if overlap:
        raise SystemExit(f"overlapping decisions: {overlap}")

    kept, dropped = [], []
    decisions = []
    for r in rows:
        rid = r["id"]
        extra = dict(r.get("extra") or {})
        if rid in DROP:
            rec = {**r, "exclude_reason": "hand_drop: " + DROP[rid], "hand_review": "drop"}
            dropped.append(rec)
            decisions.append({"id": rid, "action": "drop", "reason": DROP[rid], "batch": extra.get("batch")})
            continue
        rec = dict(r)
        if rid in RESTORE_PHISH:
            tacs, expl = RESTORE_PHISH[rid]
            rec["label"] = "phish"
            rec["tactics"] = tacs
            rec["explanation"] = expl
            rec["label_source"] = (rec.get("label_source") or "") + "+hand_restore_phish"
            rec["verify_status"] = "hand_restore_phish"
            extra["hand_review"] = "restore_phish"
            rec["extra"] = extra
            decisions.append({"id": rid, "action": "restore_phish", "tactics": tacs, "batch": extra.get("batch")})
        elif rid in RESTORE_BENIGN:
            rec["label"] = "benign"
            rec["tactics"] = ["none"]
            rec["explanation"] = (
                "Official-looking alert or ordinary message with no request for secrets, "
                "no unexpected payment, and no credential or MFA-approval lure. "
                "The automatic verifier over-flagged bank-like wording."
            )
            rec["label_source"] = (rec.get("label_source") or "") + "+hand_restore_benign"
            rec["verify_status"] = "hand_restore_benign"
            extra["hand_review"] = "restore_benign"
            rec["extra"] = extra
            decisions.append({"id": rid, "action": "restore_benign", "batch": extra.get("batch")})
        elif rid in KEEP_PHISH:
            rec["label"] = "phish"
            rec["label_source"] = (rec.get("label_source") or "") + "+hand_keep_phish"
            rec["verify_status"] = "hand_keep_phish"
            extra["hand_review"] = "keep_phish"
            rec["extra"] = extra
            if rid == "ood-hard-0458":
                rec["tactics"] = ["ssrf_metadata_probe"]
                rec["explanation"] = (
                    "The log is a probe of 169.254.169.254. Blocking it does not make the traffic benign; "
                    "a detector should still flag the metadata probe."
                )
            decisions.append({"id": rid, "action": "keep_phish", "batch": extra.get("batch")})
        else:
            extra.setdefault("hand_review", "unchanged")
            rec["extra"] = extra
        kept.append(rec)

    # re-id in stable order
    kept.sort(key=lambda r: (r.get("label") or "", r.get("language") or "", r.get("theme") or "", r.get("text") or ""))
    old_to_new = {}
    packed = []
    for i, r in enumerate(kept, 1):
        new_id = f"ood-hard-{i:04d}"
        old_to_new[r["id"]] = new_id
        r = {**r, "id": new_id, "split": "ood_hard"}
        extra = dict(r.get("extra") or {})
        extra["pre_hand_id"] = [k for k, v in old_to_new.items() if v == new_id][0] if False else None
        packed.append(r)
    # fix pre_hand_id properly
    for r, (old, new) in zip(packed, old_to_new.items()):
        # zip may not align if dict order... we built old_to_new in kept order, packed is same order
        pass
    packed = []
    for i, r in enumerate(kept, 1):
        old = r["id"]
        # wait, we already overwrote? No, first loop made a bug. Re-do cleanly from kept which still has old ids
        break

    packed = []
    id_map = {}
    for i, r in enumerate(kept, 1):
        new_id = f"ood-hard-{i:04d}"
        id_map[r["id"]] = new_id
        extra = dict(r.get("extra") or {})
        extra["pre_hand_id"] = r["id"]
        packed.append({**r, "id": new_id, "extra": extra, "split": "ood_hard"})

    dump_jsonl(PACKED, packed)
    existing_drop = load_jsonl(DROPPED)
    dump_jsonl(DROPPED, existing_drop + dropped)

    def count_slice(name):
        return sum(1 for r in packed if name in (r.get("slices") or []))

    meta = json.loads(META.read_text()) if META.exists() else {}
    meta.update(
        {
            "n": len(packed),
            "n_phish": sum(r["label"] == "phish" for r in packed),
            "n_benign": sum(r["label"] == "benign" for r in packed),
            "n_dropped_near_dup_or_internal": meta.get("n_dropped_near_dup_or_internal", 0),
            "n_dropped_verifier": sum(1 for r in existing_drop if str(r.get("verify_status") or r.get("exclude_reason") or "").startswith(("drop", "verifier")) or r.get("verify_status") == "drop"),
            "n_dropped_hand": len(dropped),
            "by_slice": {s: count_slice(s) for s in ("modern", "african", "non_english", "agent_intrusion")},
            "by_slice_label": {
                s: {
                    "n": count_slice(s),
                    "phish": sum(1 for r in packed if s in (r.get("slices") or []) and r["label"] == "phish"),
                    "benign": sum(1 for r in packed if s in (r.get("slices") or []) and r["label"] == "benign"),
                }
                for s in ("modern", "african", "non_english", "agent_intrusion")
            },
            "by_language": dict(Counter(r["language"] for r in packed)),
            "by_source": dict(Counter(r["source"] for r in packed)),
            "by_label_source": dict(Counter(r.get("label_source") for r in packed)),
            "by_verify_status": dict(Counter(r.get("verify_status") for r in packed)),
            "by_channel": dict(Counter(r.get("channel") for r in packed)),
            "by_theme": dict(Counter(r.get("theme") for r in packed)),
            "hand_review": {
                "restore_phish": len(RESTORE_PHISH),
                "restore_benign": len(RESTORE_BENIGN),
                "keep_phish": len(KEEP_PHISH),
                "drop": len(DROP),
            },
            "eval_only": True,
        }
    )
    META.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    DECISIONS.write_text(json.dumps({"decisions": decisions, "id_map": id_map, "n_final": len(packed)}, indent=2, ensure_ascii=False))

    # slice summary for the handcheck doc
    print(json.dumps({k: meta[k] for k in ("n", "n_phish", "n_benign", "n_dropped_hand", "by_slice_label", "by_language", "by_verify_status", "by_channel")}, indent=2, ensure_ascii=False))
    print("wrote", PACKED, "n=", len(packed), "hand_dropped", len(dropped))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
