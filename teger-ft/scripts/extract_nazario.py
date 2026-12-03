#!/usr/bin/env python3
"""Extract defensive text-only candidates from the public Nazario phishing corpus.

Source: https://monkey.org/~jose/phishing/  License: CC-BY-4.0 (attribution required).
Text only: no attachments, URLs defanged, skipped folder-internal/bounce stubs.
Held-out candidates only; packing applies near-dup vs ALL train and test splits.
"""
from __future__ import annotations

import json
import mailbox
import re
import sys
from email.header import decode_header, make_header
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from verify_and_pack_r5_soc import defang_text, has_live_url  # noqa: E402

SRC_DIR = ROOT / "data" / "r6" / "nazario"
OUT = SRC_DIR / "nazario_candidates.jsonl"
STATS = SRC_DIR / "extract_stats.json"
SOURCE_URL = "https://monkey.org/~jose/phishing/"
LICENSE = "CC-BY-4.0 (attribution required: Nazario, J., Phishing corpus, https://monkey.org/~jose/phishing/)"
SKIP_SUBJ = re.compile(
    r"(don't delete this message\s*--\s*folder internal data|mail delivery failed|undeliverable:|delivery status notification|returned mail:|failure notice)",
    re.I,
)
WS = re.compile(r"\s+")
MAX_CHARS = 3500


class _HTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self._skip = True
        if tag in {"br", "p", "div", "tr", "li", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self._skip = False

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def decode_hdr(val: str | None) -> str:
    if not val:
        return ""
    try:
        return str(make_header(decode_header(val)))
    except Exception:
        return str(val)


def html_to_text(raw: str) -> str:
    p = _HTML()
    try:
        p.feed(raw)
        p.close()
    except Exception:
        return re.sub(r"<[^>]+>", " ", raw)
    return " ".join(p.parts)


def part_text(part) -> str:
    ctype = (part.get_content_type() or "").lower()
    disp = str(part.get("Content-Disposition") or "").lower()
    if "attachment" in disp:
        return ""
    if ctype not in {"text/plain", "text/html"}:
        return ""
    try:
        payload = part.get_payload(decode=True) or b""
    except Exception:
        return ""
    charset = part.get_content_charset() or "utf-8"
    try:
        text = payload.decode(charset, errors="replace")
    except Exception:
        text = payload.decode("utf-8", errors="replace")
    if ctype == "text/html":
        text = html_to_text(text)
    return text


def message_text(msg) -> str:
    subj = decode_hdr(msg.get("Subject"))
    bodies = []
    if msg.is_multipart():
        # Prefer plain, fall back to html
        plains, htmls = [], []
        for part in msg.walk():
            ctype = (part.get_content_type() or "").lower()
            t = part_text(part)
            if not t.strip():
                continue
            if ctype == "text/plain":
                plains.append(t)
            elif ctype == "text/html":
                htmls.append(t)
        bodies = plains or htmls
    else:
        t = part_text(msg)
        if t.strip():
            bodies = [t]
    body = "\n".join(bodies)
    body = WS.sub(" ", body).strip()
    # drop huge quoted-printable leftovers / cid noise
    if len(body) > MAX_CHARS:
        body = body[: MAX_CHARS - 1].rsplit(" ", 1)[0] + "…"
    text = (subj.strip() + "\n\n" + body).strip() if subj.strip() else body
    return WS.sub(" ", text).strip()


def year_of(path: Path) -> str:
    m = re.search(r"(20\d{2})", path.name)
    return m.group(1) if m else ""


def main() -> int:
    files = sorted(SRC_DIR.glob("phishing-20*"))
    if not files:
        raise SystemExit(f"no nazario mboxes in {SRC_DIR}")
    kept = []
    stats = {"files": {}, "kept": 0, "skipped_internal_or_bounce": 0, "too_short": 0, "live_url_after_defang": 0}
    for path in files:
        year = year_of(path)
        n_keep = 0
        n_skip = 0
        n_short = 0
        mbox = mailbox.mbox(str(path))
        for i, msg in enumerate(mbox):
            subj = decode_hdr(msg.get("Subject"))
            if SKIP_SUBJ.search(subj or ""):
                n_skip += 1
                stats["skipped_internal_or_bounce"] += 1
                continue
            text = message_text(msg)
            if len(text) < 40:
                n_short += 1
                stats["too_short"] += 1
                continue
            text = defang_text(text)
            # extra defang of dotted IPs/hosts already handled; drop if still live
            if has_live_url(text):
                # force a more aggressive defang
                text = re.sub(r"(?i)https?://", "hxxps://", text)
                text = text.replace(".", "[.]")
            if has_live_url(text):
                stats["live_url_after_defang"] += 1
                continue
            rec = {
                "source": f"Jose Nazario Phishing Corpus ({SOURCE_URL}{path.name})",
                "source_url": f"{SOURCE_URL}{path.name}",
                "publisher": "Nazario",
                "license": LICENSE,
                "region": "mixed",
                "channel": "email",
                "language": "en",
                "text": text,
                "label": "phish",
                "tactics": ["pretexting"],
                "explanation": "Quoted from the public CC-BY-4.0 Nazario phishing corpus (hand-classified phishing email).",
                "label_source": "nazario_phishing_corpus_cc_by_4_0",
                "source_type": "public_corpus",
                "year_era": year,
                "mbox_index": i,
                "held_out": True,
                "used_for_train": False,
            }
            kept.append(rec)
            n_keep += 1
        stats["files"][path.name] = {"kept": n_keep, "skipped_internal_or_bounce": n_skip, "too_short": n_short}
    stats["kept"] = len(kept)
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in kept) + ("\n" if kept else ""))
    STATS.write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
