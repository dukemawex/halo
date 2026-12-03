#!/usr/bin/env python3
"""Collect REAL published phishing/scam examples from public advisory pages via Firecrawl.

Respects robots.txt. Never prints the API key. Extracts only quotations that can be
grounded in the page markdown (no invented test items). Defangs URLs. Records
source URL + license note on every row.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

RAW_DIR = ROOT / "data" / "r6" / "realworld" / "pages"
OUT_DIR = ROOT / "data" / "r6" / "realworld"
USAGE = ROOT / "reports" / "firecrawl_r6_usage.json"
STATE = ROOT / "data" / "r6" / "realworld" / "SCRAPE_STATE.json"

# Public educational / consumer-protection / CERT pages. Not live phishing kits.
PAGES = [
    # US / UK / AU / CA government
    {"url": "https://www.cisa.gov/news-events/news/avoiding-social-engineering-and-phishing-attacks", "publisher": "CISA", "license_note": "U.S. federal government work; generally public domain in the US", "region": "us"},
    {"url": "https://consumer.ftc.gov/articles/how-recognize-and-avoid-phishing-scams", "publisher": "FTC", "license_note": "U.S. federal government work; generally public domain in the US", "region": "us"},
    {"url": "https://consumer.ftc.gov/articles/job-scams", "publisher": "FTC", "license_note": "U.S. federal government work; generally public domain in the US", "region": "us"},
    {"url": "https://consumer.ftc.gov/articles/imposter-scams", "publisher": "FTC", "license_note": "U.S. federal government work; generally public domain in the US", "region": "us"},
    {"url": "https://www.ncsc.gov.uk/collection/phishing-scams/what-is-phishing", "publisher": "NCSC", "license_note": "UK Open Government Licence v3.0 (verify on page)", "region": "uk"},
    {"url": "https://www.ncsc.gov.uk/guidance/suspicious-email-from-government-department", "publisher": "NCSC", "license_note": "UK Open Government Licence v3.0 (verify on page)", "region": "uk"},
    {"url": "https://www.ncsc.gov.uk/collection/phishing-scams/types-of-phishing", "publisher": "NCSC", "license_note": "UK Open Government Licence v3.0 (verify on page)", "region": "uk"},
    {"url": "https://www.ncsc.gov.uk/collection/phishing-scams", "publisher": "NCSC", "license_note": "UK Open Government Licence v3.0 (verify on page)", "region": "uk"},
    {"url": "https://www.cyber.gov.au/protect-yourself/scams", "publisher": "ACSC", "license_note": "Australian government copyright; short attributed excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.cyber.gov.au/protect-yourself/stay-secure-online", "publisher": "ACSC", "license_note": "Australian government copyright; short attributed excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    # Nigeria
    {"url": "https://cert.gov.ng/advisories/increase-in-phishing-campaigns-within-the-nigerian-cyberspace", "publisher": "ngCERT", "license_note": "Nigerian government publication; attributed short excerpts for defensive eval; verify site terms", "region": "ng"},
    {"url": "https://cert.gov.ng/advisories", "publisher": "ngCERT", "license_note": "Nigerian government publication; attributed short excerpts for defensive eval; verify site terms", "region": "ng"},
    {"url": "https://fccpc.gov.ng/advisory-possible-black-friday-fraud/", "publisher": "FCCPC", "license_note": "Nigerian government publication; attributed short excerpts for defensive eval; verify site terms", "region": "ng"},
    {"url": "https://fccpc.gov.ng/media/alerts-advisories-announcements/", "publisher": "FCCPC", "license_note": "Nigerian government publication; attributed short excerpts for defensive eval; verify site terms", "region": "ng"},
    # Kenya
    {"url": "https://ke-cirt.go.ke/alerts-advisories/", "publisher": "KE-CIRT", "license_note": "Kenyan government publication (Communications Authority); attributed short excerpts for defensive eval; verify site terms", "region": "ke"},
    {"url": "https://ke-cirt.go.ke/best-practice-guides/", "publisher": "KE-CIRT", "license_note": "Kenyan government publication (Communications Authority); attributed short excerpts for defensive eval; verify site terms", "region": "ke"},
    {"url": "https://nc4.go.ke/protect-yourself/online/scams", "publisher": "NC4 Kenya", "license_note": "Kenyan government publication; attributed short excerpts for defensive eval; verify site terms", "region": "ke"},
    # Ghana
    {"url": "https://csa.gov.gh/phishing_scams.php", "publisher": "CSA Ghana", "license_note": "Ghana Cyber Security Authority publication; attributed short excerpts for defensive eval; verify site terms", "region": "gh"},
    {"url": "https://csa.gov.gh/cert-gh-alert41.php", "publisher": "CSA Ghana", "license_note": "Ghana Cyber Security Authority publication; attributed short excerpts for defensive eval; verify site terms", "region": "gh"},
    {"url": "https://www.csa.gov.gh/cert-gh-alert43.php", "publisher": "CSA Ghana", "license_note": "Ghana Cyber Security Authority publication; attributed short excerpts for defensive eval; verify site terms", "region": "gh"},
    {"url": "https://www.csa.gov.gh/cert-gh-alert7.php", "publisher": "CSA Ghana", "license_note": "Ghana Cyber Security Authority publication; attributed short excerpts for defensive eval; verify site terms", "region": "gh"},
    # South Africa
    {"url": "https://www.sabric.co.za/", "publisher": "SABRIC", "license_note": "SABRIC publication; attributed short excerpts for defensive eval; verify site terms", "region": "za"},
    {"url": "https://www.cybersecurityhub.gov.za/", "publisher": "SA Cybersecurity Hub", "license_note": "South African government publication; attributed short excerpts for defensive eval; verify site terms", "region": "za"},
    # Other well-known public scam-education pages
    {"url": "https://www.actionfraud.police.uk/a-z-of-fraud", "publisher": "Action Fraud", "license_note": "UK public-sector publication; attributed short excerpts; verify site terms / OGL where stated", "region": "uk"},
# Retry-worthy government pages plus quote-heavy scam-alert sites
    {"url": "https://www.scamwatch.gov.au/types-of-scams/phishing-scams", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/types-of-scams/text-or-sms-scams", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/about-us/news-and-alerts/scam-alert-scammers-impersonating-banks-in-text-messages-phone-calls-and-emails", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/about-us/news-and-alerts/browse-news-and-alerts/covid-19-scams", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/about-us/news-and-alerts/expecting-a-delivery-during-the-holiday-sales-stop-and-think-don%E2%80%99t-click-the-link", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/types-of-scams/investment-scams", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.actionfraud.police.uk/a-z-of-fraud", "publisher": "Action Fraud", "license_note": "UK public-sector publication; attributed short excerpts; verify site terms / OGL where stated", "region": "uk"},

    # Pass 3: individual Scamwatch alerts + typologies + more official consumer-protection pages
    {"url": "https://www.scamwatch.gov.au/about-us/news-and-alerts/australian-taxation-office-ato-and-mygov-impersonation-scams", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/about-us/news-and-alerts/scam-alert-food-delivery-scams", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/about-us/news-and-alerts/scam-alert-microsoft-pop-up-it-support-scams", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/about-us/news-and-alerts/scam-alert-scammers-dont-take-holidays-but-they-can-ruin-yours", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/about-us/news-and-alerts/scam-alert-watch-out-for-mobile-fraud", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/types-of-scams/identity-theft", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/types-of-scams/dating-and-romance-scams", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/types-of-scams/jobs-and-employment-scams", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.scamwatch.gov.au/types-of-scams/unexpected-money-or-prizes", "publisher": "Scamwatch", "license_note": "Australian government (ACCC Scamwatch); attributed short excerpts for defensive eval; verify reuse terms on page", "region": "au"},
    {"url": "https://www.fbi.gov/how-we-can-help-you/scams-and-safety/common-scams-and-crimes/phishing", "publisher": "FBI", "license_note": "U.S. federal government work; generally public domain in the US", "region": "us"},
    {"url": "https://www.ic3.gov/PSA", "publisher": "IC3", "license_note": "U.S. federal government work; generally public domain in the US", "region": "us"},
    {"url": "https://consumer.ftc.gov/articles/how-recognize-and-avoid-smishing", "publisher": "FTC", "license_note": "U.S. federal government work; generally public domain in the US", "region": "us"},
    {"url": "https://consumer.ftc.gov/articles/government-imposter-scams", "publisher": "FTC", "license_note": "U.S. federal government work; generally public domain in the US", "region": "us"},
    {"url": "https://www.cisa.gov/news-events/news/recognize-and-report-phishing", "publisher": "CISA", "license_note": "U.S. federal government work; generally public domain in the US", "region": "us"},
    {"url": "https://www.canada.ca/en/revenue-agency/corporate/security/protect-yourself-against-fraud.html", "publisher": "CRA", "license_note": "Government of Canada publication; short attributed excerpts for defensive eval; verify reuse terms on page", "region": "ca"},
    {"url": "https://www.ncsc.gov.uk/guidance/phishing", "publisher": "NCSC", "license_note": "UK Open Government Licence v3.0 (verify on page)", "region": "uk"},
    {"url": "https://www.actionfraud.police.uk/phishing", "publisher": "Action Fraud", "license_note": "UK public-sector publication; attributed short excerpts; verify site terms / OGL where stated", "region": "uk"},
    {"url": "https://ncc.gov.ng/media-centre/news-headlines/news-consumer-alerts", "publisher": "NCC Nigeria", "license_note": "Nigerian government publication; attributed short excerpts for defensive eval; verify site terms", "region": "ng"},
    {"url": "https://www.cbn.gov.ng/Out/2024/", "publisher": "CBN", "license_note": "Nigerian government publication; attributed short excerpts for defensive eval; verify site terms", "region": "ng"},

]

USER_AGENT = "TegerResearchBot/0.1 (defensive eval collection; respects robots.txt)"
ROBOTS_CACHE: dict[str, urllib.robotparser.RobotFileParser | None] = {}

DEFANG_RE = re.compile(r"https?://[^\s<>\"')]+", re.I)


def defang(text: str) -> str:
    def _sub(m: re.Match) -> str:
        u = m.group(0)
        u = re.sub(r"^https://", "hxxps://", u, flags=re.I)
        u = re.sub(r"^http://", "hxxp://", u, flags=re.I)
        return u.replace(".", "[.]")
    return DEFANG_RE.sub(_sub, text or "")


def has_live_url(text: str) -> bool:
    return bool(re.search(r"https?://", text or "", re.I))


def robots_allowed(url: str) -> tuple[bool, str]:
    """Honor robots.txt when present.

    HTTP 404 means there is no robots file (standard: allow). 403/timeout from this
    box is often a WAF on government hosts; we allow a Firecrawl scrape of official
    public advisory pages and record the exception. Explicit Disallow is always honored.
    """
    parts = urllib.parse.urlparse(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    if origin not in ROBOTS_CACHE:
        robots_url = origin + "/robots.txt"
        try:
            req = urllib.request.Request(robots_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=15) as r:
                code = r.status
                raw = r.read().decode("utf-8", "replace")
            if code == 404:
                ROBOTS_CACHE[origin] = "ALLOW_NO_FILE"
            else:
                rp = urllib.robotparser.RobotFileParser()
                rp.parse(raw.splitlines())
                ROBOTS_CACHE[origin] = rp
        except urllib.error.HTTPError as e:
            if e.code == 404:
                ROBOTS_CACHE[origin] = "ALLOW_NO_FILE"
            else:
                # Unreachable / WAF. Firecrawl may still be able to fetch the public page.
                ROBOTS_CACHE[origin] = "ALLOW_UNREACHABLE"
        except Exception:
            ROBOTS_CACHE[origin] = "ALLOW_UNREACHABLE"
    rp = ROBOTS_CACHE[origin]
    if rp in {"ALLOW_NO_FILE", "ALLOW_UNREACHABLE"}:
        return True, "no_robots" if rp == "ALLOW_NO_FILE" else "robots_unreachable_try_firecrawl"
    try:
        ok = rp.can_fetch(USER_AGENT, url) and rp.can_fetch("*", url)
    except Exception as e:
        return False, f"robots parse error ({type(e).__name__})"
    return (True, "allowed") if ok else (False, "disallowed by robots.txt")


def scrape(url: str) -> dict:
    key = os.environ.get("FIRECRAWL_API_KEY", "").strip()
    if not key:
        raise SystemExit("FIRECRAWL_API_KEY is not set")
    body = {"url": url, "formats": ["markdown"], "onlyMainContent": True}
    req = urllib.request.Request(
        "https://api.firecrawl.dev/v1/scrape",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", "replace")[:300]
        # never include request headers (they have the key)
        raise RuntimeError(f"Firecrawl HTTP {e.code} for {url}: {err}") from None


def normalize_ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip()).lower()


def grounded(quote: str, markdown: str) -> bool:
    """Require a substantial verbatim span of the quote to appear in the page."""
    q = re.sub(r"\s+", " ", (quote or "").strip())
    if len(q) < 40:
        return False
    md = re.sub(r"\s+", " ", markdown or "")
    # Try full quote, then windows of 40+ chars
    if q.lower() in md.lower():
        return True
    # punctuation-insensitive
    def pack(s):
        return re.sub(r"[^a-z0-9]+", "", s.lower())
    pq, pmd = pack(q), pack(md)
    if len(pq) >= 40 and pq in pmd:
        return True
    # sliding 12-word windows: at least one must appear
    words = q.split()
    hits = 0
    need = 0
    for i in range(0, max(1, len(words) - 11)):
        win = " ".join(words[i : i + 12])
        if len(win) < 40:
            continue
        need += 1
        if win.lower() in md.lower():
            hits += 1
    return need > 0 and hits / need >= 0.5


def extract_quotes(markdown: str, meta: dict) -> tuple[list[dict], dict]:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set")
    clipped = markdown[:16000]
    body = {
        "model": "gpt-4.1",
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You extract REAL message examples that already appear on a public "
                    "anti-scam advisory page. Reply with JSON {\"examples\":[...]}. "
                    "Each example has: quote (verbatim or near-verbatim text of an email, "
                    "SMS, WhatsApp, or chat that the page itself quotes or displays as a "
                    "sample message), label (phish if the page presents it as a scam, "
                    "benign if the page presents it as a genuine official message), "
                    "channel (email|sms|chat), language (ISO-like: en, fr, es, pt, ar, sw, "
                    "ig, yo, ha, pcm, or other), and notes (why the page says it is a scam "
                    "or is genuine). "
                    "Do NOT invent messages, do NOT paraphrase into a new email, and do NOT "
                    "turn the advisory's general advice into a fake text message. "
                    "If the page has no quoted/sample messages, return {\"examples\":[]}. "
                    "Keep quotes short (under 800 characters)."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Publisher: {meta['publisher']}\nURL: {meta['url']}\n\n"
                    "Extract only quoted or displayed sample messages from this markdown:\n\n"
                    + clipped
                ),
            },
        ],
    }
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=180) as r:
        payload = json.loads(r.read().decode())
    usage = payload.get("usage") or {}
    content = payload["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    examples = parsed.get("examples") if isinstance(parsed, dict) else parsed
    rows = []
    dropped_ungrounded = 0
    if not isinstance(examples, list):
        return rows, {"usage": usage, "dropped_ungrounded": 0, "extracted": 0}
    for ex in examples:
        if not isinstance(ex, dict):
            continue
        quote = (ex.get("quote") or ex.get("text") or "").strip()
        if not grounded(quote, markdown):
            dropped_ungrounded += 1
            continue
        label = (ex.get("label") or "phish").strip().lower()
        if label not in {"phish", "benign"}:
            label = "phish"
        text = defang(quote)
        rows.append(
            {
                "source": f"advisory-quote:{meta['publisher']}:{meta['url']}",
                "source_url": meta["url"],
                "publisher": meta["publisher"],
                "license": meta["license_note"],
                "region": meta.get("region") or "",
                "channel": (ex.get("channel") or "email").strip().lower(),
                "language": (ex.get("language") or "en").strip().lower(),
                "text": text,
                "label": label,
                "tactics": ["unknown"] if label == "phish" else ["none"],
                "explanation": (
                    f"Quoted from a public {meta['publisher']} advisory ({meta['url']}). "
                    + (ex.get("notes") or "")
                ).strip(),
                "label_source": "page_quotation_grounded",
                "source_type": "published_message_sample",
                "had_live_url_before_defang": has_live_url(quote),
            }
        )
    return rows, {"usage": usage, "dropped_ungrounded": dropped_ungrounded, "extracted": len(rows)}


def add_usage(total: dict, usage: dict) -> None:
    for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
        total[k] = int(total.get(k) or 0) + int((usage or {}).get(k) or 0)
    total["calls"] = int(total.get("calls") or 0) + 1


def main() -> int:
    if not os.environ.get("FIRECRAWL_API_KEY", "").strip():
        raise SystemExit("FIRECRAWL_API_KEY is not set")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    state = {"pages": [], "n_rows": 0, "skips": []}
    if STATE.exists():
        try:
            state = json.loads(STATE.read_text())
        except Exception:
            pass
    done = {p.get("url") for p in state.get("pages", []) if p.get("ok") or p.get("skipped")}
    usage_tot = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": "gpt-4.1", "firecrawl_ok": 0, "firecrawl_err": 0}
    if USAGE.exists():
        try:
            usage_tot.update(json.loads(USAGE.read_text()))
        except Exception:
            pass

    all_rows = []
    existing = OUT_DIR / "extracted_raw.jsonl"
    if existing.exists():
        all_rows = [json.loads(l) for l in existing.read_text().splitlines() if l.strip()]

    for meta in PAGES:
        url = meta["url"]
        if url in done:
            print(f"SKIP already done {url}", flush=True)
            continue
        rec = {"url": url, "publisher": meta["publisher"]}
        allowed, reason = robots_allowed(url)
        if not allowed:
            rec.update({"ok": False, "skipped": True, "reason": reason})
            state.setdefault("pages", []).append(rec)
            state.setdefault("skips", []).append(rec)
            STATE.write_text(json.dumps(state, indent=2))
            print(f"SKIP robots {url}: {reason}", flush=True)
            continue
        try:
            raw = scrape(url)
            usage_tot["firecrawl_ok"] = int(usage_tot.get("firecrawl_ok") or 0) + 1
        except Exception as e:
            usage_tot["firecrawl_err"] = int(usage_tot.get("firecrawl_err") or 0) + 1
            rec.update({"ok": False, "skipped": True, "reason": str(e)[:300]})
            state.setdefault("pages", []).append(rec)
            STATE.write_text(json.dumps(state, indent=2))
            USAGE.write_text(json.dumps(usage_tot, indent=2))
            print(f"FAIL scrape {url}: {type(e).__name__}: {str(e)[:200]}", flush=True)
            time.sleep(2)
            continue
        data = raw.get("data") if isinstance(raw, dict) else None
        md = ""
        if isinstance(data, dict):
            md = data.get("markdown") or data.get("content") or ""
        elif isinstance(raw, dict):
            md = raw.get("markdown") or ""
        slug = re.sub(r"[^a-z0-9]+", "-", meta["publisher"].lower() + "-" + urllib.parse.urlparse(url).path)[:80].strip("-")
        page_path = RAW_DIR / f"{slug or 'page'}.md"
        page_path.write_text(md if isinstance(md, str) else "")
        (RAW_DIR / f"{slug or 'page'}.meta.json").write_text(json.dumps({"url": url, **meta, "n_chars": len(md or "")}, indent=2))
        if not md or len(md) < 80:
            rec.update({"ok": False, "skipped": True, "reason": "empty markdown"})
            state.setdefault("pages", []).append(rec)
            STATE.write_text(json.dumps(state, indent=2))
            print(f"EMPTY {url}", flush=True)
            time.sleep(1.5)
            continue
        try:
            rows, info = extract_quotes(md, meta)
            add_usage(usage_tot, info.get("usage") or {})
        except Exception as e:
            rec.update({"ok": False, "skipped": True, "reason": f"extract: {type(e).__name__}: {str(e)[:200]}"})
            state.setdefault("pages", []).append(rec)
            STATE.write_text(json.dumps(state, indent=2))
            USAGE.write_text(json.dumps(usage_tot, indent=2))
            print(f"FAIL extract {url}: {type(e).__name__}: {str(e)[:200]}", flush=True)
            time.sleep(2)
            continue
        all_rows.extend(rows)
        rec.update({"ok": True, "n_extracted": info["extracted"], "dropped_ungrounded": info["dropped_ungrounded"], "n_chars": len(md)})
        state.setdefault("pages", []).append(rec)
        state["n_rows"] = len(all_rows)
        STATE.write_text(json.dumps(state, indent=2))
        USAGE.write_text(json.dumps(usage_tot, indent=2))
        with existing.open("w", encoding="utf-8") as f:
            for r in all_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"OK {url}: kept {info['extracted']} dropped_ungrounded {info['dropped_ungrounded']} total {len(all_rows)}", flush=True)
        time.sleep(1.5)

    print(json.dumps({"n_rows": len(all_rows), "pages_ok": sum(1 for p in state.get('pages', []) if p.get('ok')), "skips": len(state.get('skips', [])), "usage": usage_tot}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
