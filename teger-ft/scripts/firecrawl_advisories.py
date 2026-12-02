#!/usr/bin/env python3
"""Scrape public phishing advisories with Firecrawl, then extract training examples.

Public educational pages only. Never prints the API key.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from taxonomy import TACTICS  # noqa: E402

RAW = ROOT / "data" / "raw" / "advisories"
OUT = ROOT / "data" / "generated" / "advisories.jsonl"
USAGE = ROOT / "reports" / "firecrawl_advisory_usage.json"

# Public government / vendor education pages (not live phishing kits).
PAGES = [
    {
        "url": "https://www.cisa.gov/news-events/news/avoiding-social-engineering-and-phishing-attacks",
        "publisher": "CISA",
        "license_note": "U.S. federal government work; generally public domain in the US",
    },
    {
        "url": "https://consumer.ftc.gov/articles/how-recognize-and-avoid-phishing-scams",
        "publisher": "FTC",
        "license_note": "U.S. federal government work; generally public domain in the US",
    },
    {
        "url": "https://www.ncsc.gov.uk/collection/phishing-scams/what-is-phishing",
        "publisher": "NCSC",
        "license_note": "UK Open Government Licence (verify on page)",
    },
    {
        "url": "https://www.ncsc.gov.uk/guidance/suspicious-email-from-government-department",
        "publisher": "NCSC",
        "license_note": "UK Open Government Licence (verify on page)",
    },
]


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
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"Firecrawl HTTP {e.code} for {url}: {err}") from None


def extract_examples(markdown: str, meta: dict) -> list[dict]:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise SystemExit("OPENAI_API_KEY is required to turn advisories into examples")
    # Keep the prompt grounded: only use cues that appear on the page.
    clipped = markdown[:12000]
    body = {
        "model": "gpt-4.1-mini",
        "temperature": 0.3,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You turn a public anti-phishing advisory into defensive training examples. "
                    "Reply with JSON {\"examples\":[...]}. Each example has channel "
                    "(email|sms|chat), text, label (phish|benign), tactics (Teger slugs), "
                    "explanation. Invent a realistic message that illustrates a pattern the "
                    "advisory actually describes; do not copy long copyrighted passages. "
                    "Cite the advisory publisher in the explanation. "
                    "Valid slugs: " + ", ".join(sorted(TACTICS)) + ". "
                    "Benign examples must use tactics [\"none\"]."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Publisher: {meta['publisher']}\nURL: {meta['url']}\n"
                    "Write 4 phishing illustrations and 1 benign contrast, all clearly "
                    "grounded in this advisory markdown:\n\n" + clipped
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
    parsed = json.loads(payload["choices"][0]["message"]["content"])
    examples = parsed.get("examples") if isinstance(parsed, dict) else parsed
    rows = []
    if not isinstance(examples, list):
        return rows
    for ex in examples:
        if not isinstance(ex, dict):
            continue
        text = (ex.get("text") or "").strip()
        label = (ex.get("label") or "").strip().lower()
        if label not in {"phish", "benign"} or len(text) < 20:
            continue
        tactics = ex.get("tactics") or []
        if isinstance(tactics, str):
            tactics = [tactics]
        tactics = [t for t in tactics if t]
        if label == "benign":
            tactics = ["none"]
        else:
            tactics = [t for t in tactics if t in TACTICS] or ["pretexting"]
        explanation = (ex.get("explanation") or "").strip()
        if not explanation:
            continue
        rows.append(
            {
                "source": f"advisory:{meta['publisher']}:{meta['url']}",
                "license": meta["license_note"],
                "channel": (ex.get("channel") or "email").strip().lower()
                if (ex.get("channel") or "email").strip().lower() in {"email", "sms", "chat"}
                else "email",
                "text": text,
                "label": label,
                "tactics": tactics,
                "explanation": explanation,
                "label_source": "advisory_grounded_synthetic",
            }
        )
    usage = payload.get("usage") or {}
    return rows, usage


def main() -> int:
    if not os.environ.get("FIRECRAWL_API_KEY", "").strip():
        print("FIRECRAWL_API_KEY is not set. Skipping.", file=sys.stderr)
        return 2
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    report = {"pages": [], "n_examples": 0, "openai_tokens": 0, "firecrawl_ok": 0, "firecrawl_failed": 0}
    all_rows: list[dict] = []
    for i, meta in enumerate(PAGES, 1):
        url = meta["url"]
        print(f"scrape {i}/{len(PAGES)}: {url}", flush=True)
        try:
            result = scrape(url)
        except Exception as e:
            report["firecrawl_failed"] += 1
            report["pages"].append({"url": url, "ok": False, "error": str(e)[:240]})
            print("  failed:", type(e).__name__)
            continue
        data = result.get("data") or result
        md = (data.get("markdown") or data.get("content") or "").strip()
        status = "ok" if md else "empty"
        slug = f"{i:02d}-{meta['publisher'].lower()}.md"
        (RAW / slug).write_text(f"# {url}\n\n{md}\n", encoding="utf-8")
        report["firecrawl_ok"] += 1
        page_info = {"url": url, "ok": True, "status": status, "markdown_chars": len(md), "file": slug}
        if md and os.environ.get("OPENAI_API_KEY", "").strip():
            try:
                rows, usage = extract_examples(md, meta)
                all_rows.extend(rows)
                page_info["n_examples"] = len(rows)
                report["openai_tokens"] += int((usage or {}).get("total_tokens") or 0)
            except Exception as e:
                page_info["extract_error"] = str(e)[:240]
        report["pages"].append(page_info)
        time.sleep(0.5)

    with OUT.open("w", encoding="utf-8") as f:
        for j, r in enumerate(all_rows, 1):
            r["id"] = f"adv-{j:04d}"
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    report["n_examples"] = len(all_rows)
    USAGE.parent.mkdir(parents=True, exist_ok=True)
    USAGE.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"wrote {OUT}")
    return 0 if report["firecrawl_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
