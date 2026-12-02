#!/usr/bin/env python3
"""Build a frozen 90-item general-ability set: 50 GSM8K (MIT) + 40 ARC-Easy (CC-BY-SA)."""
from __future__ import annotations

import json
import random
from pathlib import Path

from huggingface_hub import hf_hub_download

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "general_standard.jsonl"
SEED = 42
N_GSM = 50
N_ARC = 40


def _load_jsonl_or_parquet(path: Path) -> list[dict]:
    if path.suffix == ".jsonl" or path.name.endswith(".json"):
        rows = []
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".json" and text.lstrip().startswith("["):
            return json.loads(text)
        for line in text.splitlines():
            if line.strip():
                rows.append(json.loads(line))
        return rows
    import pyarrow.parquet as pq

    return pq.read_table(path).to_pylist()


def main() -> int:
    # GSM8K main/test
    # Prefer parquet/json via snapshot file listing
    from huggingface_hub import list_repo_files

    gsm_files = list(list_repo_files("openai/gsm8k", repo_type="dataset"))
    arc_files = list(list_repo_files("allenai/ai2_arc", repo_type="dataset"))
    print("gsm8k files sample", gsm_files[:20])
    print("arc files sample", arc_files[:20])

    # datasets lib is more reliable for configs
    from datasets import load_dataset

    gsm = load_dataset("openai/gsm8k", "main", split="test")
    arc = load_dataset("allenai/ai2_arc", "ARC-Easy", split="test")
    print("gsm", len(gsm), "rev", getattr(gsm, "info", None) and gsm.info.dataset_name)
    print("arc", len(arc))

    rng = random.Random(SEED)
    gsm_idx = list(range(len(gsm)))
    arc_idx = list(range(len(arc)))
    rng.shuffle(gsm_idx)
    rng.shuffle(arc_idx)
    gsm_idx = sorted(gsm_idx[:N_GSM])  # keep stable file order of the chosen sample? better keep shuffled-but-frozen order
    # actually keep the shuffled order of the first N after shuffle so it's a reproducible sample
    rng = random.Random(SEED)
    gsm_idx = list(range(len(gsm)))
    arc_idx = list(range(len(arc)))
    rng.shuffle(gsm_idx)
    rng.shuffle(arc_idx)
    gsm_idx = gsm_idx[:N_GSM]
    arc_idx = arc_idx[:N_ARC]

    rows = []
    for i, idx in enumerate(gsm_idx):
        ex = gsm[idx]
        q = (ex.get("question") or "").strip()
        a = (ex.get("answer") or "").strip()
        rows.append(
            {
                "id": f"gsm8k-{idx:04d}",
                "source": "openai/gsm8k",
                "license": "MIT",
                "category": "math_gsm8k",
                "user": (
                    "Solve the following grade-school math problem. "
                    "Show brief working, then put the final numeric answer on its own line as '#### <number>'.\n\n"
                    + q
                ),
                "answer": a,
                "accept": {"type": "gsm8k_number", "value": a},
                "origin_index": idx,
            }
        )
    for i, idx in enumerate(arc_idx):
        ex = arc[idx]
        q = (ex.get("question") or "").strip()
        choices = ex.get("choices") or {}
        labels = list(choices.get("label") or [])
        texts = list(choices.get("text") or [])
        gold = str(ex.get("answerKey") or "").strip().upper()
        # map 1-4 to A-D if needed
        if gold in {"1", "2", "3", "4"}:
            gold = "ABCD"[int(gold) - 1]
        lines = []
        gold_text = ""
        for lab, txt in zip(labels, texts):
            lab_s = str(lab).strip().upper()
            if lab_s in {"1", "2", "3", "4"}:
                lab_s = "ABCD"[int(lab_s) - 1]
            lines.append(f"{lab_s}. {txt}")
            if lab_s == gold:
                gold_text = str(txt)
        prompt = (
            "Answer the multiple-choice science question. "
            "Reply with a single letter (A, B, C, or D) on the first line, then a brief justification.\n\n"
            f"{q}\n\n" + "\n".join(lines)
        )
        rows.append(
            {
                "id": f"arc-easy-{idx:04d}",
                "source": "allenai/ai2_arc",
                "license": "CC-BY-SA-4.0",
                "category": "science_arc_easy",
                "user": prompt,
                "answer": gold,
                "accept": {"type": "arc_choice", "value": gold, "choice_text": gold_text},
                "origin_index": idx,
            }
        )

    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    meta = {
        "seed": SEED,
        "n": len(rows),
        "n_gsm8k": N_GSM,
        "n_arc_easy": N_ARC,
        "gsm8k": "openai/gsm8k main test, MIT",
        "arc": "allenai/ai2_arc ARC-Easy test, CC-BY-SA",
        "gsm8k_indices": gsm_idx,
        "arc_indices": arc_idx,
    }
    (ROOT / "eval" / "general_standard_meta.json").write_text(json.dumps(meta, indent=2))
    print("wrote", OUT, "n=", len(rows))
    print(json.dumps(meta, indent=2)[:500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
