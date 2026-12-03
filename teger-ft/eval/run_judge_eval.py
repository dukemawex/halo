#!/usr/bin/env python3
"""Judge-facing scorer for the Teger Halo ft-hf submission.

Downloads public Hugging Face artifacts only (no private volume, no local
processed/ cache). Writes metrics to --output-dir, which must be outside the
repo checkout. Works on the official Halo 1.3.0 image.

Examples, from a clean checkout of the public competition branch:

  python teger-ft/eval/run_judge_eval.py \\
      --model Qwen/Qwen3-4B-Instruct-2507 \\
      --dataset duke01/teger-phishing-r3 --split test \\
      --output-dir /tmp/teger-eval-base

  python teger-ft/eval/run_judge_eval.py \\
      --model duke01/teger-qwen3-4b-phishing-lora \\
      --dataset duke01/teger-phishing-r3 --split test \\
      --output-dir /tmp/teger-eval-r3

  # 30-minute run.command smoke
  python teger-ft/eval/run_judge_eval.py \\
      --model duke01/teger-qwen3-4b-phishing-lora \\
      --dataset duke01/teger-phishing-r3 --split test \\
      --max-samples 32 --output-dir /tmp/teger-smoke

Decoding is greedy (do_sample=False). --seed is accepted for interface
compatibility with a 3-seed judge loop; it does not change greedy outputs.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

from metrics import extract_json_obj, normalize_pred, score_predictions  # noqa: E402
from schema import SYSTEM_PROMPT, SYSTEM_PROMPT_EXTENDED, SYSTEM_PROMPT_SOC  # noqa: E402
from score_general import load_probe, score_probe  # noqa: E402

DEFAULT_DATASET = "duke01/teger-phishing-r3"
DEFAULT_BASE = "Qwen/Qwen3-4B-Instruct-2507"
SPLIT_FILES = {
    "test": ("test_sft.jsonl", "test_raw.jsonl"),
    "gold_test_r2": ("gold_test_r2_sft.jsonl", "gold_test_r2_raw.jsonl"),
}


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def hf_file(repo: str, filename: str, repo_type: str = "dataset") -> Path:
    from huggingface_hub import hf_hub_download

    token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or True
    path = hf_hub_download(repo_id=repo, filename=filename, repo_type=repo_type, token=token)
    return Path(path)


def is_peft(model_id: str) -> bool:
    local = Path(model_id)
    if local.exists():
        return (local / "adapter_config.json").exists()
    try:
        from huggingface_hub import hf_hub_download

        token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or True
        hf_hub_download(repo_id=model_id, filename="adapter_config.json", repo_type="model", token=token)
        return True
    except Exception:
        return False


def read_adapter_base(model_id: str) -> str | None:
    try:
        local = Path(model_id)
        cfg_path = local / "adapter_config.json" if local.exists() else hf_file(model_id, "adapter_config.json", "model")
        cfg = json.loads(Path(cfg_path).read_text())
        return cfg.get("base_model_name_or_path") or cfg.get("base_model_name")
    except Exception:
        return None


def render_with(tok, messages: list[dict]) -> str:
    prompt_msgs = [m for m in messages if m.get("role") != "assistant"]
    kwargs = {"tokenize": False, "add_generation_prompt": True}
    try:
        return tok.apply_chat_template(prompt_msgs, enable_thinking=False, **kwargs)
    except TypeError:
        return tok.apply_chat_template(prompt_msgs, **kwargs)


def brief(scored: dict) -> dict:
    b, fmt, tac = scored["binary"], scored["format"], scored["tactics"]
    return {
        "n": scored.get("n_gold"),
        "accuracy": b["accuracy"],
        "phish_precision": b["phish_precision"],
        "phish_recall": b["phish_recall"],
        "phish_f1": b["phish_f1"],
        "false_positive_rate_benign": b["false_positive_rate_benign"],
        "format_valid_rate": fmt["format_valid_rate"],
        "tactic_set_micro_f1": tac["tactic_set_micro"]["f1"],
    }


def load_split(dataset: str, split: str, max_samples: int | None, seed: int) -> tuple[list[dict], list[dict], str]:
    """Return (sft_or_prompt_rows, golds, kind) where kind is 'phishing' or 'general'."""
    if split in SPLIT_FILES:
        sft_name, raw_name = SPLIT_FILES[split]
        sft_rows = load_jsonl(hf_file(dataset, sft_name))
        golds = load_jsonl(hf_file(dataset, raw_name))
        if max_samples is not None and max_samples < len(sft_rows):
            # first N in file order (deterministic smoke); golds aligned by id
            sft_rows = sft_rows[:max_samples]
            keep = {r["id"] for r in sft_rows}
            golds = [g for g in golds if g["id"] in keep]
        return sft_rows, golds, "phishing"

    if split in {"general", "general_probe"}:
        # Prefer the copy shipped in the checkout; fall back to the public dataset.
        local = ROOT / "eval" / "general_probe.jsonl"
        items = load_probe(local if local.exists() else hf_file(dataset, "general_probe.jsonl"))
        if max_samples is not None:
            items = items[:max_samples]
        return items, items, "general"

    if split in {"general_standard", "general_extended"}:
        local = ROOT / "eval" / "general_standard.jsonl"
        if not local.exists():
            raise FileNotFoundError(f"missing {local}; ship general_standard.jsonl in the checkout")
        items = load_probe(local)
        if max_samples is not None:
            items = items[:max_samples]
        return items, items, "general"

    if split in {"ood", "ood_spamassassin", "ood_hard"}:
        fname = "ood_hard.jsonl" if split == "ood_hard" else "ood_spamassassin.jsonl"
        # packed raw file may live under data/ood_hard when running locally
        candidates = [
            ROOT / "eval" / fname,
            ROOT / "eval" / "ood_hard.raw.jsonl",
            ROOT / "data" / "ood_hard" / "ood_hard.raw.jsonl",
        ]
        local = next((c for c in candidates if c.exists()), None)
        if local is None:
            raise FileNotFoundError(f"missing {fname} (looked in {candidates})")
        rows = load_jsonl(local)
        if max_samples is not None:
            rows = rows[:max_samples]
        # ood_hard includes a 2026 log-channel / agent-intrusion slice and is
        # scored with the extended prompt (new slugs + log inputs). Official
        # test/gold keep the training SYSTEM_PROMPT baked into their SFT rows.
        prompt = SYSTEM_PROMPT_EXTENDED if split == "ood_hard" else SYSTEM_PROMPT
        sft = []
        for r in rows:
            sft.append(
                {
                    "id": r["id"],
                    "messages": [
                        {"role": "system", "content": prompt},
                        {"role": "user", "content": f"Channel: {r.get('channel') or 'email'}\n\n{r['text'].strip()}"},
                    ],
                }
            )
        return sft, rows, "phishing"

    if split in {"soc_agentic", "soc"}:
        candidates = [
            ROOT / "eval" / "soc_agentic.raw.jsonl",
            ROOT / "data" / "r5_soc" / "soc_agentic.raw.jsonl",
        ]
        local = next((c for c in candidates if c.exists()), None)
        if local is None:
            # Public dataset also ships this file after the R5 publish.
            try:
                rows = load_jsonl(hf_file(dataset, "soc_agentic.raw.jsonl"))
            except Exception as e:
                raise FileNotFoundError(f"missing soc_agentic.raw.jsonl (looked in {candidates} and Hub {dataset}): {e}") from e
        else:
            rows = load_jsonl(local)
        if max_samples is not None:
            rows = rows[:max_samples]
        sft = []
        for r in rows:
            sft.append(
                {
                    "id": r["id"],
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT_SOC},
                        {"role": "user", "content": f"Channel: {r.get('channel') or 'alert'}\n\n{r['text'].strip()}"},
                    ],
                }
            )
        return sft, rows, "phishing"

    if split in {"realworld", "realworld_test", "real_world"}:
        candidates = [
            ROOT / "eval" / "realworld_test.jsonl",
            ROOT / "eval" / "realworld_test.raw.jsonl",
            ROOT / "data" / "r6" / "realworld" / "realworld_test.jsonl",
            ROOT / "data" / "r6" / "realworld" / "realworld_test.raw.jsonl",
        ]
        local = next((c for c in candidates if c.exists()), None)
        if local is None:
            raise FileNotFoundError(f"missing realworld_test.jsonl (looked in {candidates})")
        rows = load_jsonl(local)
        if max_samples is not None:
            rows = rows[:max_samples]
        sft = []
        for r in rows:
            sft.append(
                {
                    "id": r["id"],
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": f"Channel: {r.get('channel') or 'email'}\n\n{r['text'].strip()}"},
                    ],
                }
            )
        return sft, rows, "phishing"

    raise SystemExit(f"unknown split {split}")



def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", required=True, help="HF model id or local path (base or PEFT adapter)")
    p.add_argument("--dataset", default=DEFAULT_DATASET, help="Public HF dataset repo")
    p.add_argument("--split", default="test", help="test | gold_test_r2 | general | general_standard | ood_spamassassin | ood_hard | soc_agentic | realworld")
    p.add_argument("--output-dir", required=True, help="Directory outside the repo checkout")
    p.add_argument("--base-model", default=None, help="Override base model for a PEFT adapter")
    p.add_argument("--max-samples", type=int, default=None)
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--max-new-tokens", type=int, default=768)
    p.add_argument("--max-input-tokens", type=int, default=3072)
    p.add_argument("--seed", type=int, default=42, help="Accepted for judge 3-seed loops; unused under greedy decode")
    p.add_argument("--do-sample", action="store_true", help="Off by default. Not used for reported numbers.")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    sft_rows, golds, kind = load_split(args.dataset, args.split, args.max_samples, args.seed)

    peft = is_peft(args.model)
    base_id = args.base_model or (read_adapter_base(args.model) if peft else args.model) or DEFAULT_BASE
    print(f"model={args.model} peft={peft} base={base_id} split={args.split} n={len(sft_rows)} greedy={not args.do_sample}", flush=True)

    tok = AutoTokenizer.from_pretrained(base_id, trust_remote_code=True)
    tok.padding_side = "left"
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token

    if kind == "phishing":
        prompts = [render_with(tok, r["messages"]) for r in sft_rows]
        ids = [r["id"] for r in sft_rows]
        parse_json = True
        gen_tokens = args.max_new_tokens
    else:
        def render_probe(item: dict) -> str:
            msgs = [
                {"role": "system", "content": "You are a helpful assistant. Follow the instructions exactly."},
                {"role": "user", "content": item["user"]},
            ]
            return render_with(tok, msgs)

        prompts = [render_probe(it) for it in sft_rows]
        ids = [it["id"] for it in sft_rows]
        parse_json = False
        gen_tokens = min(args.max_new_tokens, 256)

    torch.backends.cuda.matmul.allow_tf32 = True
    print(f"loading {base_id}", flush=True)
    model = AutoModelForCausalLM.from_pretrained(
        base_id, torch_dtype=torch.bfloat16, device_map="auto", trust_remote_code=True
    )
    if peft:
        from peft import PeftModel

        print(f"loading adapter {args.model}", flush=True)
        model = PeftModel.from_pretrained(model, args.model)
    model.eval()
    device = next(model.parameters()).device

    @torch.inference_mode()
    def generate_pack() -> list[dict]:
        outs: list[dict] = []
        t0 = time.time()
        n = len(prompts)
        bs = args.batch_size
        for i in range(0, n, bs):
            chunk = prompts[i : i + bs]
            enc = tok(chunk, return_tensors="pt", padding=True, truncation=True, max_length=args.max_input_tokens)
            enc = {k: v.to(device) for k, v in enc.items()}
            gen_kw = dict(
                max_new_tokens=gen_tokens,
                do_sample=bool(args.do_sample),
                pad_token_id=tok.pad_token_id,
                eos_token_id=tok.eos_token_id,
            )
            if args.do_sample:
                gen_kw["temperature"] = 0.7
                gen_kw["top_p"] = 0.9
            try:
                gen = model.generate(**enc, **gen_kw)
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                texts = []
                for single in chunk:
                    one = tok([single], return_tensors="pt", padding=True, truncation=True, max_length=args.max_input_tokens)
                    one = {k: v.to(device) for k, v in one.items()}
                    g = model.generate(**one, **gen_kw)
                    texts.append(tok.decode(g[0][one["input_ids"].shape[1] :], skip_special_tokens=True))
            else:
                prompt_len = enc["input_ids"].shape[1]
                texts = tok.batch_decode(gen[:, prompt_len:], skip_special_tokens=True)
            for rec_id, text in zip(ids[i : i + bs], texts):
                row = {"id": rec_id, "raw": text, "model": args.model}
                if parse_json:
                    obj, st = extract_json_obj(text)
                    row.update(normalize_pred(obj, st))
                outs.append(row)
            done = min(i + bs, n)
            if done == n or done % (bs * 8) == 0 or i == 0:
                elapsed = time.time() - t0
                rate = done / elapsed if elapsed else 0
                print(f"{args.split}: {done}/{n} in {elapsed:.1f}s ({rate:.2f} ex/s)", flush=True)
        return outs

    t0 = time.time()
    preds = generate_pack()
    elapsed = time.time() - t0

    pred_path = out_dir / "preds.jsonl"
    with pred_path.open("w", encoding="utf-8") as f:
        for row in preds:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    if kind == "phishing":
        scored = score_predictions(golds, preds)
        summary = brief(scored)
        if args.split in {"soc_agentic", "soc"} or any(g.get("task") for g in golds[:5]):
            try:
                from score_soc_agentic import score as score_soc
                scored["soc_fields"] = score_soc(golds, preds)
                summary["soc_fields"] = scored["soc_fields"]
            except Exception as e:
                summary["soc_fields_error"] = str(e)
        (out_dir / "metrics.json").write_text(json.dumps(scored, indent=2, ensure_ascii=False))
    else:
        scored = score_probe(golds, preds)
        summary = {"n": scored["n"], "n_correct": scored["n_correct"], "accuracy": scored["accuracy"], "by_category": scored["by_category"]}
        # drop raw item dumps from the compact metrics? keep them, useful
        (out_dir / "metrics.json").write_text(json.dumps(scored, indent=2, ensure_ascii=False))

    payload = {
        "model": args.model,
        "base_model": base_id,
        "dataset": args.dataset,
        "split": args.split,
        "n": len(sft_rows),
        "max_samples": args.max_samples,
        "do_sample": bool(args.do_sample),
        "seed": args.seed,
        "max_new_tokens": gen_tokens,
        "elapsed_sec": elapsed,
        "summary": summary,
    }
    (out_dir / "summary.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    print(json.dumps({"ok": True, **payload}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
