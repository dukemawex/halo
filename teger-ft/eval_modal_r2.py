#!/usr/bin/env python3
"""Round-2 held-out eval on Modal (stardukeza, 1x H100). Private only. No Hub push.

Reuses round-1 predictions on the frozen original test set for zero-shot, ckpt-306,
and TF-IDF. This job scores: r2 on original test + new gold test + general probe;
zero-shot and r1 ckpt-306 on the new gold test + general probe only.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import modal

APP_NAME = "halo-teger-ft-eval-r2"
VOLUME_NAME = "halo-teger-ft"
IMAGE_TAG = "public.ecr.aws/whitecircle/halo:hopper-1.3.0"
LOCAL_ROOT = Path(__file__).resolve().parent
BASE_MODEL = "Qwen/Qwen3-4B-Instruct-2507"
CKPT_306 = "/mnt/halo/checkpoints/teger-qwen3-4b-lora-full/checkpoint-306"
CKPT_R2 = "/mnt/halo/checkpoints/teger-qwen3-4b-lora-r2"
FORBIDDEN = frozenset({"dukemawex", "nikechukwu009"})


def assert_credited_modal_workspace() -> None:
    token_id = os.environ.get("MODAL_TOKEN_ID", "").strip()
    token_secret = os.environ.get("MODAL_TOKEN_SECRET", "").strip()
    if not token_id or not token_secret:
        raise SystemExit("Holding eval: MODAL_TOKEN_ID / MODAL_TOKEN_SECRET are not set.")
    profile = os.environ.get("MODAL_PROFILE", "").strip()
    if profile in FORBIDDEN:
        raise SystemExit(f"Refusing MODAL_PROFILE={profile}. Use stardukeza only.")


app = modal.App(APP_NAME)
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=False, version=2)

image = (
    modal.Image.from_registry(IMAGE_TAG)
    .entrypoint([])
    .run_commands(
        "pip install --upgrade 'typing_extensions>=4.14' 'aiohttp>=3.12' 'whitehalo==1.3.0'"
    )
    .env(
        {
            "PYTHONPATH": "/workspace:/opt/teger-src",
            "CUDA_DEVICE_MAX_CONNECTIONS": "1",
            "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
            "HF_HOME": "/mnt/halo/hf",
            "HF_HUB_CACHE": "/mnt/halo/hf/hub",
            "TRANSFORMERS_CACHE": "/mnt/halo/hf/hub",
            "HF_DATASETS_CACHE": "/mnt/halo/hf/datasets",
            "TMPDIR": "/mnt/halo/tmp",
            "HALO_DATA_ROOT": "/mnt/halo",
            "HALO_IN_CONTAINER": "1",
            "WANDB_DISABLED": "true",
            "HF_HUB_DISABLE_PROGRESS_BARS": "1",
        }
    )
    .add_local_dir(str(LOCAL_ROOT / "data" / "smoke"), remote_path="/opt/teger-smoke", copy=True)
    .add_local_file(str(LOCAL_ROOT / "taxonomy.py"), remote_path="/opt/teger-src/taxonomy.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "metrics.py"), remote_path="/opt/teger-src/metrics.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "score_general.py"), remote_path="/opt/teger-src/score_general.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "general_probe.jsonl"), remote_path="/opt/teger-src/general_probe.jsonl", copy=True)
)

hf_secret = modal.Secret.from_local_environ(["HF_TOKEN"])


def _latest_ckpt(root: Path) -> Path:
    ckpts = sorted(root.glob("checkpoint-*"), key=lambda p: int(p.name.split("-")[1]))
    if not ckpts:
        raise FileNotFoundError(f"no checkpoint-* under {root}")
    return ckpts[-1]


@app.function(
    image=image,
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[hf_secret],
    timeout=3 * 60 * 60,
    memory=32768,
)
def run_r2_eval(batch_size: int = 16, max_new_tokens: int = 400, max_input_tokens: int = 3072) -> dict:
    import time

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    sys.path.insert(0, "/opt/teger-src")
    from metrics import extract_json_obj, normalize_pred, score_predictions  # type: ignore
    from score_general import load_probe, score_probe  # type: ignore

    started = time.time()
    volume.reload()

    orig_sft = Path("/mnt/halo/teger-ft/data/processed/test.jsonl")
    orig_raw = Path("/mnt/halo/teger-ft/data/processed/test.raw.jsonl")
    gold_sft = Path("/mnt/halo/teger-ft/data/processed_r2/gold_test_r2.jsonl")
    gold_raw = Path("/mnt/halo/teger-ft/data/processed_r2/gold_test_r2.raw.jsonl")
    for p in (orig_sft, orig_raw, gold_sft, gold_raw):
        if not p.exists():
            raise FileNotFoundError(str(p))

    def load_jsonl(path: Path):
        return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]

    orig_sft_rows, orig_golds = load_jsonl(orig_sft), load_jsonl(orig_raw)
    gold_sft_rows, gold_golds = load_jsonl(gold_sft), load_jsonl(gold_raw)
    probe_items = load_probe(Path("/opt/teger-src/general_probe.jsonl"))

    tok = AutoTokenizer.from_pretrained(BASE_MODEL, trust_remote_code=True)
    tok.padding_side = "left"
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token

    def render(messages: list[dict]) -> str:
        prompt_msgs = [m for m in messages if m.get("role") != "assistant"]
        kwargs = {"tokenize": False, "add_generation_prompt": True}
        try:
            return tok.apply_chat_template(prompt_msgs, enable_thinking=False, **kwargs)
        except TypeError:
            return tok.apply_chat_template(prompt_msgs, **kwargs)

    def render_probe(item: dict) -> str:
        msgs = [
            {"role": "system", "content": "You are a helpful assistant. Follow the instructions exactly."},
            {"role": "user", "content": item["user"]},
        ]
        return render(msgs)

    orig_prompts = [render(r["messages"]) for r in orig_sft_rows]
    orig_ids = [r["id"] for r in orig_sft_rows]
    gold_prompts = [render(r["messages"]) for r in gold_sft_rows]
    gold_ids = [r["id"] for r in gold_sft_rows]
    gen_prompts = [render_probe(it) for it in probe_items]
    gen_ids = [it["id"] for it in probe_items]

    torch.backends.cuda.matmul.allow_tf32 = True
    print(f"loading base {BASE_MODEL}", flush=True)
    model = AutoModelForCausalLM.from_pretrained(
        BASE_MODEL, torch_dtype=torch.bfloat16, device_map="auto", trust_remote_code=True
    )
    model.eval()
    device = next(model.parameters()).device

    @torch.inference_mode()
    def generate_pack(cur_model, prompts: list[str], ids: list[str], tag: str, parse_json: bool) -> list[dict]:
        cur_model.eval()
        outs: list[dict] = []
        t0 = time.time()
        n = len(prompts)
        for i in range(0, n, batch_size):
            chunk = prompts[i : i + batch_size]
            enc = tok(chunk, return_tensors="pt", padding=True, truncation=True, max_length=max_input_tokens)
            enc = {k: v.to(device) for k, v in enc.items()}
            try:
                gen = cur_model.generate(
                    **enc,
                    max_new_tokens=max_new_tokens if parse_json else 128,
                    do_sample=False,
                    pad_token_id=tok.pad_token_id,
                    eos_token_id=tok.eos_token_id,
                )
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                texts = []
                for single in chunk:
                    one = tok([single], return_tensors="pt", padding=True, truncation=True, max_length=max_input_tokens)
                    one = {k: v.to(device) for k, v in one.items()}
                    g = cur_model.generate(
                        **one,
                        max_new_tokens=max_new_tokens if parse_json else 128,
                        do_sample=False,
                        pad_token_id=tok.pad_token_id,
                        eos_token_id=tok.eos_token_id,
                    )
                    texts.append(tok.decode(g[0][one["input_ids"].shape[1] :], skip_special_tokens=True))
            else:
                prompt_len = enc["input_ids"].shape[1]
                texts = tok.batch_decode(gen[:, prompt_len:], skip_special_tokens=True)
            for rec_id, text in zip(ids[i : i + batch_size], texts):
                row = {"id": rec_id, "raw": text, "model": tag}
                if parse_json:
                    obj, st = extract_json_obj(text)
                    row.update(normalize_pred(obj, st))
                outs.append(row)
            done = min(i + batch_size, n)
            if done == n or done % (batch_size * 8) == 0 or i == 0:
                elapsed = time.time() - t0
                rate = done / elapsed if elapsed else 0
                print(f"{tag}: {done}/{n} in {elapsed:.1f}s ({rate:.2f} ex/s)", flush=True)
        return outs

    def write_and_score(golds, preds, dest: Path) -> dict:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.with_suffix(".jsonl").open("w", encoding="utf-8") as f:
            for row in preds:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        scored = score_predictions(golds, preds)
        dest.write_text(json.dumps(scored, indent=2, ensure_ascii=False))
        return scored

    out_dir = Path("/mnt/halo/teger-ft/eval_r2")
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1) zero-shot on new gold + general only
    print("zero-shot gold+general", flush=True)
    zs_gold = generate_pack(model, gold_prompts, gold_ids, "zero_shot_qwen3_4b", True)
    zs_gen = generate_pack(model, gen_prompts, gen_ids, "zero_shot_qwen3_4b", False)
    results = {
        "zero_shot_gold_test_r2": write_and_score(gold_golds, zs_gold, out_dir / "metrics_zero_shot_gold_test_r2.json"),
        "zero_shot_general": score_probe(probe_items, zs_gen),
    }
    with (out_dir / "preds_zero_shot_general.jsonl").open("w") as f:
        for r in zs_gen:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out_dir / "metrics_zero_shot_general.json").write_text(json.dumps(results["zero_shot_general"], indent=2))

    # 2) r1 ckpt-306 on new gold + general
    print("loading adapter ckpt-306", flush=True)
    model = PeftModel.from_pretrained(model, CKPT_306, adapter_name="ckpt306")
    model.set_adapter("ckpt306")
    p306_gold = generate_pack(model, gold_prompts, gold_ids, "lora_ckpt306", True)
    p306_gen = generate_pack(model, gen_prompts, gen_ids, "lora_ckpt306", False)
    results["ckpt306_gold_test_r2"] = write_and_score(gold_golds, p306_gold, out_dir / "metrics_ckpt306_gold_test_r2.json")
    results["ckpt306_general"] = score_probe(probe_items, p306_gen)
    with (out_dir / "preds_ckpt306_general.jsonl").open("w") as f:
        for r in p306_gen:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out_dir / "metrics_ckpt306_general.json").write_text(json.dumps(results["ckpt306_general"], indent=2))

    # 3) r2 adapter on original test + gold + general
    r2_root = Path(CKPT_R2)
    r2_ckpt = _latest_ckpt(r2_root)
    print(f"loading adapter r2 {r2_ckpt}", flush=True)
    model.load_adapter(str(r2_ckpt), adapter_name="ckptr2")
    model.set_adapter("ckptr2")
    r2_orig = generate_pack(model, orig_prompts, orig_ids, "lora_r2", True)
    r2_gold = generate_pack(model, gold_prompts, gold_ids, "lora_r2", True)
    r2_gen = generate_pack(model, gen_prompts, gen_ids, "lora_r2", False)
    results["r2_original_test"] = write_and_score(orig_golds, r2_orig, out_dir / "metrics_r2_original_test.json")
    results["r2_gold_test_r2"] = write_and_score(gold_golds, r2_gold, out_dir / "metrics_r2_gold_test_r2.json")
    results["r2_general"] = score_probe(probe_items, r2_gen)
    with (out_dir / "preds_r2_general.jsonl").open("w") as f:
        for r in r2_gen:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out_dir / "metrics_r2_general.json").write_text(json.dumps(results["r2_general"], indent=2))

    def brief_bin(scored):
        b, fmt, tac = scored["binary"], scored["format"], scored["tactics"]
        return {
            "accuracy": b["accuracy"],
            "phish_precision": b["phish_precision"],
            "phish_recall": b["phish_recall"],
            "phish_f1": b["phish_f1"],
            "false_positive_rate_benign": b["false_positive_rate_benign"],
            "format_valid_rate": fmt["format_valid_rate"],
            "tactic_set_micro_f1": tac["tactic_set_micro"]["f1"],
        }

    summary = {
        "r2_checkpoint": str(r2_ckpt),
        "ckpt306": CKPT_306,
        "elapsed_sec": round(time.time() - started, 1),
        "n_original_test": len(orig_golds),
        "n_gold_test_r2": len(gold_golds),
        "n_general_probe": len(probe_items),
        "original_test": {"lora_r2": brief_bin(results["r2_original_test"])},
        "gold_test_r2": {
            "lora_r2": brief_bin(results["r2_gold_test_r2"]),
            "lora_ckpt306": brief_bin(results["ckpt306_gold_test_r2"]),
            "zero_shot_qwen3_4b": brief_bin(results["zero_shot_gold_test_r2"]),
        },
        "general_probe": {
            "lora_r2": {k: results["r2_general"][k] for k in ("n", "n_correct", "accuracy", "by_category")},
            "lora_ckpt306": {k: results["ckpt306_general"][k] for k in ("n", "n_correct", "accuracy", "by_category")},
            "zero_shot_qwen3_4b": {k: results["zero_shot_general"][k] for k in ("n", "n_correct", "accuracy", "by_category")},
        },
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    volume.commit()
    return summary


@app.local_entrypoint()
def main(batch_size: int = 16) -> None:
    assert_credited_modal_workspace()
    reports = LOCAL_ROOT / "reports"
    reports.mkdir(exist_ok=True)
    print("r2 eval: 1x H100, r2 on orig+gold+general; 306 and zero-shot on gold+general only")
    out = run_r2_eval.remote(batch_size=batch_size)
    (reports / "eval_r2_modal_summary.json").write_text(json.dumps(out, indent=2))
    print("eval r2 done:", json.dumps(out, indent=2))
