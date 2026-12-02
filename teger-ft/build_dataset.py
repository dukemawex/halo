#!/usr/bin/env python3
"""Build a privately staged, openly licensed phishing / social-engineering SFT set."""
from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from huggingface_hub import hf_hub_download

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
PROCESSED = DATA / "processed"
SMOKE = DATA / "smoke"
CACHE = ROOT / ".hf-cache"
TEGER_PATTERNS = Path("/workspace/teger-ai/dataset/patterns/seed-0001.jsonl")

sys.path.insert(0, str(ROOT))
from schema import Record  # noqa: E402
from weak_labels import (  # noqa: E402
    tactics_from_darkknight,
    tactics_from_text,
    template_explanation,
)

SEED = 42
MIN_CHARS = 20
MAX_CHARS = 4000


def sha_id(source: str, text: str) -> str:
    h = hashlib.sha256(f"{source}\n{normalize(text)}".encode("utf-8", "replace")).hexdigest()
    return f"teger-{h[:16]}"


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def guess_channel(text: str, hint: str | None = None) -> str:
    if hint:
        return hint
    t = text.strip()
    if re.match(r"^(https?://|www\.)\S+$", t, re.I) or (" " not in t and "." in t and len(t) < 300):
        return "url"
    if len(t) <= 320 and not re.search(r"(?i)\b(subject:|from:|dear (sir|madam|customer|user))\b", t):
        return "sms"
    return "email"


def clip(text: str) -> str | None:
    t = (text or "").replace("\x00", " ").strip()
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    if len(t) < MIN_CHARS or len(t) > MAX_CHARS:
        return None
    return t


def add(records: list[Record], rec: Record, seen: set[str]) -> None:
    key = normalize(rec.text)
    if not key or key in seen:
        return
    errs = rec.validate()
    if errs:
        return
    seen.add(key)
    records.append(rec)


def load_ealvaradob_texts(seen: set[str]) -> list[Record]:
    path = Path(
        hf_hub_download(
            repo_id="ealvaradob/phishing-dataset",
            repo_type="dataset",
            filename="texts.json",
            cache_dir=str(CACHE),
        )
    )
    data = json.loads(path.read_text())
    out: list[Record] = []
    for row in data:
        text = clip(str(row.get("text") or ""))
        if text is None:
            continue
        label = "phish" if int(row["label"]) == 1 else "benign"
        tactics = tactics_from_text(text, label)
        rec = Record(
            id=sha_id("ealvaradob/phishing-dataset:texts", text),
            source="ealvaradob/phishing-dataset:texts",
            license="apache-2.0",
            channel=guess_channel(text),
            text=text,
            label=label,
            tactics=tactics,
            explanation=template_explanation(label, tactics, text),
            label_source="gold_binary+weak_tactics",
        )
        add(out, rec, seen)
    return out


def load_ealvaradob_urls(seen: set[str], cap_each: int = 1500) -> list[Record]:
    path = Path(
        hf_hub_download(
            repo_id="ealvaradob/phishing-dataset",
            repo_type="dataset",
            filename="urls.json",
            cache_dir=str(CACHE),
        )
    )
    data = json.loads(path.read_text())
    buckets = {"phish": [], "benign": []}
    rng = random.Random(SEED)
    rng.shuffle(data)
    for row in data:
        text = clip(str(row.get("text") or ""))
        if text is None:
            continue
        label = "phish" if int(row["label"]) == 1 else "benign"
        if len(buckets[label]) >= cap_each:
            continue
        tactics = tactics_from_text(text, label)
        if label == "phish" and tactics == ["unknown"]:
            tactics = ["link_manipulation"]
            expl = template_explanation(
                label,
                tactics,
                text,
                extra="This record is a URL labeled phishing in the source corpus",
            )
        else:
            expl = template_explanation(label, tactics, text)
        rec = Record(
            id=sha_id("ealvaradob/phishing-dataset:urls", text),
            source="ealvaradob/phishing-dataset:urls",
            license="apache-2.0",
            channel="url",
            text=text,
            label=label,
            tactics=tactics,
            explanation=expl,
            label_source="gold_binary+weak_tactics",
        )
        if rec.validate():
            continue
        key = normalize(rec.text)
        if key in seen:
            continue
        seen.add(key)
        buckets[label].append(rec)
        if len(buckets["phish"]) >= cap_each and len(buckets["benign"]) >= cap_each:
            break
    return buckets["phish"] + buckets["benign"]


def load_darkknight(seen: set[str]) -> list[Record]:
    path = Path(
        hf_hub_download(
            repo_id="darkknight25/phishing_benign_email_dataset",
            repo_type="dataset",
            filename="phishing and benign email dataset.jsonl",
            cache_dir=str(CACHE),
        )
    )
    out: list[Record] = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        subject = (row.get("subject") or "").strip()
        body = (row.get("body") or "").strip()
        sender = (row.get("spoofed_sender") or "").strip()
        parts = []
        if sender:
            parts.append(f"From: {sender}")
        if subject:
            parts.append(f"Subject: {subject}")
        parts.append(body)
        text = clip("\n".join(parts))
        if text is None:
            continue
        label = "phish" if str(row.get("label")).lower() in {"phishing", "phish", "1"} else "benign"
        tactics = tactics_from_darkknight(row.get("intent") or "", row.get("technique") or "", text, label)
        extra = ""
        if label == "phish":
            bits = [b for b in (row.get("intent"), row.get("technique")) if b and b != "None"]
            if bits:
                extra = "Source annotation: " + "; ".join(bits)
        rec = Record(
            id=sha_id("darkknight25/phishing_benign_email_dataset", text),
            source="darkknight25/phishing_benign_email_dataset",
            license="mit",
            channel="email",
            text=text,
            label=label,
            tactics=tactics,
            explanation=template_explanation(label, tactics, text, extra=extra),
            label_source="gold_binary+annotated_tactics",
            extra={"intent": row.get("intent"), "technique": row.get("technique")},
        )
        add(out, rec, seen)
    return out


def load_teger(seen: set[str]) -> list[Record]:
    out: list[Record] = []
    for line in TEGER_PATTERNS.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        text = clip(row["example_text"])
        if text is None:
            continue
        rec = Record(
            id=f"teger-gold-{row['id']}",
            source="teger-ai/dataset/patterns (MIT, Teger AI Team 2026)",
            license="mit",
            channel=row.get("source_type") or "email",
            text=text,
            label="phish",
            tactics=[row["tactic"]],
            explanation=row["explanation"].strip(),
            label_source="teger_gold",
            extra={"title": row.get("title"), "severity": row.get("severity")},
        )
        add(out, rec, seen)
    return out



def load_generated(seen: set[str]) -> list[Record]:
    out: list[Record] = []
    gen = DATA / "generated"
    if not gen.exists():
        return out
    for path in sorted(gen.glob("*.jsonl")):
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            text = clip(row.get("text") or "")
            if text is None:
                continue
            rec = Record(
                id=str(row.get("id") or sha_id(row.get("source") or path.name, text)),
                source=str(row.get("source") or path.name),
                license=str(row.get("license") or "unknown"),
                channel=str(row.get("channel") or guess_channel(text)),
                text=text,
                label=str(row["label"]),
                tactics=list(row.get("tactics") or []),
                explanation=str(row.get("explanation") or ""),
                label_source=str(row.get("label_source") or "generated"),
            )
            add(out, rec, seen)
    return out

def stratified_split(records: list[Record]) -> None:
    """Assign split in place. Teger gold always goes to test. seed=42."""
    rng = random.Random(SEED)
    groups: dict[tuple, list[Record]] = defaultdict(list)
    gold: list[Record] = []
    for r in records:
        if r.label_source == "teger_gold":
            gold.append(r)
            continue
        # Coarser key so the small agent-threat gold set is represented in test/val.
        if r.label_source == "openai_synthetic_gold_agent_threats":
            key = ("agent_gold", r.label)
        else:
            key = (r.label, r.channel, r.source)
        groups[key].append(r)
    for r in gold:
        r.split = "test"
    for key, items in groups.items():
        rng.shuffle(items)
        n = len(items)
        n_test = max(1, int(round(n * 0.15))) if n >= 8 else (1 if n >= 5 else 0)
        n_val = max(1, int(round(n * 0.10))) if n >= 8 else (1 if n >= 6 else 0)
        if n_test + n_val >= n:
            n_val = 0
            n_test = min(n_test, max(0, n - 1))
        for i, r in enumerate(items):
            if i < n_test:
                r.split = "test"
            elif i < n_test + n_val:
                r.split = "val"
            else:
                r.split = "train"


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def summarize(records: list[Record]) -> dict:
    def count(pred):
        return dict(Counter(pred(r) for r in records))

    return {
        "n": len(records),
        "by_split": count(lambda r: r.split),
        "by_label": count(lambda r: r.label),
        "by_channel": count(lambda r: r.channel),
        "by_source": count(lambda r: r.source),
        "by_license": count(lambda r: r.license),
        "by_label_source": count(lambda r: r.label_source),
        "tactics": dict(Counter(t for r in records for t in r.tactics)),
    }


def make_smoke(records: list[Record], n_train: int = 240, n_test: int = 80) -> tuple[list[Record], list[Record]]:
    rng = random.Random(SEED)
    train = [r for r in records if r.split == "train"]
    test = [r for r in records if r.split == "test"]
    # Prefer a balanced label mix and keep all teger gold in smoke test if they fit.
    gold = [r for r in test if r.label_source == "teger_gold"]
    rest_test = [r for r in test if r not in gold]
    rng.shuffle(train)
    rng.shuffle(rest_test)

    def take_balanced(pool: list[Record], n: int) -> list[Record]:
        by = defaultdict(list)
        for r in pool:
            by[r.label].append(r)
        out: list[Record] = []
        labels = ["phish", "benign"]
        i = 0
        while len(out) < n and any(by[l] for l in labels):
            lab = labels[i % 2]
            if by[lab]:
                out.append(by[lab].pop())
            i += 1
        return out

    smoke_train = take_balanced(train, n_train)
    need_test = max(0, n_test - len(gold))
    smoke_test = gold + take_balanced(rest_test, need_test)
    rng.shuffle(smoke_test)
    return smoke_train, smoke_test


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    SMOKE.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    records: list[Record] = []
    chunks = [
        ("teger", load_teger),
        ("darkknight", load_darkknight),
        ("ealvaradob_texts", load_ealvaradob_texts),
        ("ealvaradob_urls", load_ealvaradob_urls),
        ("generated", load_generated),
    ]
    built = {}
    for name, fn in chunks:
        part = fn(seen)
        built[name] = len(part)
        records.extend(part)
        print(f"loaded {name}: {len(part)}", flush=True)

    stratified_split(records)
    raw_path = PROCESSED / "records.jsonl"
    write_jsonl(raw_path, [r.to_dict() for r in records])
    for split in ("train", "val", "test"):
        rows = [r.to_sft() for r in records if r.split == split]
        write_jsonl(PROCESSED / f"{split}.jsonl", rows)
        write_jsonl(PROCESSED / f"{split}.raw.jsonl", [r.to_dict() for r in records if r.split == split])

    smoke_train, smoke_test = make_smoke(records)
    write_jsonl(SMOKE / "train.jsonl", [r.to_sft() for r in smoke_train])
    write_jsonl(SMOKE / "test.jsonl", [r.to_sft() for r in smoke_test])
    write_jsonl(SMOKE / "train.raw.jsonl", [r.to_dict() for r in smoke_train])
    write_jsonl(SMOKE / "test.raw.jsonl", [r.to_dict() for r in smoke_test])

    report = {
        "seed": SEED,
        "loaded_parts": built,
        "full": summarize(records),
        "smoke_train": summarize(smoke_train),
        "smoke_test": summarize(smoke_test),
        "sources": [
            {
                "id": "ealvaradob/phishing-dataset",
                "license": "apache-2.0",
                "used": "texts.json (email/SMS-like bodies) and a cap of 1,500 phish + 1,500 benign urls.json rows",
                "notes": "Binary labels are gold. Tactics and explanations are weak/template labels except where cues fire.",
            },
            {
                "id": "darkknight25/phishing_benign_email_dataset",
                "license": "mit",
                "used": "all 200 subject/body emails with intent and technique annotations",
                "notes": "Binary labels and free-text technique/intent mapped into the Teger taxonomy.",
            },
            {
                "id": "teger-ai dataset/patterns (public MIT)",
                "license": "mit",
                "used": "12 gold explained patterns, all held out in test",
                "notes": "Sanitized/synthetic pattern examples, not victim mail.",
            },
        ],
        "held_out": "seed 42, stratified 15% test / 10% val / 75% train by (label, channel, source); all Teger gold in test; agent-threat gold split ~15/10/75 by label so new tactics appear in every split",
        "pending": [
            "OpenAI synthetic hard cases (OPENAI_API_KEY missing on this box)",
            "Firecrawl public advisory scrape (FIRECRAWL_API_KEY missing on this box)",
        ],
    }
    (PROCESSED / "stats.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
