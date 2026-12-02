#!/usr/bin/env python3
"""Held-out eval on Modal (stardukeza, 1x H100). Private volume only. No Hub push.

Runs zero-shot Qwen3-4B-Instruct-2507, then LoRA checkpoint-306 and checkpoint-300
in one job so the base model is loaded once.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import modal

APP_NAME = "halo-teger-ft-eval"
VOLUME_NAME = "halo-teger-ft"
IMAGE_TAG = "public.ecr.aws/whitecircle/halo:hopper-1.3.0"
LOCAL_ROOT = Path(__file__).resolve().parent
BASE_MODEL = "Qwen/Qwen3-4B-Instruct-2507"
CKPT_ROOT = "/mnt/halo/checkpoints/teger-qwen3-4b-lora-full"
TEST_SFT = "/mnt/halo/teger-ft/data/processed/test.jsonl"
TEST_RAW = "/mnt/halo/teger-ft/data/processed/test.raw.jsonl"
FORBIDDEN_MODAL_PROFILES = frozenset({"dukemawex", "nikechukwu009"})


def assert_credited_modal_workspace() -> None:
    token_id = os.environ.get("MODAL_TOKEN_ID", "").strip()
    token_secret = os.environ.get("MODAL_TOKEN_SECRET", "").strip()
    if not token_id or not token_secret:
        raise SystemExit(
            "Holding the Modal eval run: MODAL_TOKEN_ID and MODAL_TOKEN_SECRET "
            "are not set. Do not use the dukemawex or nikechukwu009 Modal profiles."
        )
    profile = os.environ.get("MODAL_PROFILE", "").strip()
    if profile in FORBIDDEN_MODAL_PROFILES:
        raise SystemExit(
            f"Refusing to run with MODAL_PROFILE={profile}. Halo credits are not "
            "on dukemawex or nikechukwu009."
        )


app = modal.App(APP_NAME)
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=False, version=2)

# Same base/pip layers as train_modal.py so Modal can reuse the cached image.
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
)

hf_secret = modal.Secret.from_local_environ(["HF_TOKEN"])


def _score_and_write(golds, preds, dest: Path) -> dict:
    sys.path.insert(0, "/opt/teger-src")
    from metrics import score_predictions  # type: ignore

    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.with_suffix(".jsonl").open("w", encoding="utf-8") as f:
        for row in preds:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    scored = score_predictions(golds, preds)
    dest.write_text(json.dumps(scored, indent=2, ensure_ascii=False))
    return scored


@app.function(
    image=image,
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[hf_secret],
    timeout=3 * 60 * 60,
    memory=32768,
)
def run_heldout_eval(batch_size: int = 16, max_new_tokens: int = 400, max_input_tokens: int = 3072) -> dict:
    import time

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    sys.path.insert(0, "/opt/teger-src")
    from metrics import extract_json_obj, normalize_pred, score_predictions  # type: ignore

    started = time.time()
    volume.reload()
    test_sft = Path(TEST_SFT)
    test_raw = Path(TEST_RAW)
    if not test_sft.exists() or not test_raw.exists():
        raise FileNotFoundError("test jsonl missing on volume")
    sft_rows = [json.loads(l) for l in test_sft.read_text().splitlines() if l.strip()]
    golds = [json.loads(l) for l in test_raw.read_text().splitlines() if l.strip()]
    if len(sft_rows) != len(golds):
        raise RuntimeError(f"sft/raw length mismatch {len(sft_rows)} vs {len(golds)}")

    torch.backends.cuda.matmul.allow_tf32 = True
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

    prompts = [render(r["messages"]) for r in sft_rows]
    ids = [r["id"] for r in sft_rows]

    print(f"loading base {BASE_MODEL} ({len(prompts)} test rows)", flush=True)
    model = AutoModelForCausalLM.from_pretrained(
        BASE_MODEL,
        torch_dtype=torch.bfloat16,
        device_map="auto",
        trust_remote_code=True,
    )
    model.eval()
    device = next(model.parameters()).device

    @torch.inference_mode()
    def generate_all(cur_model, tag: str) -> list[dict]:
        cur_model.eval()
        outs: list[dict] = []
        t0 = time.time()
        n = len(prompts)
        for i in range(0, n, batch_size):
            chunk = prompts[i : i + batch_size]
            enc = tok(
                chunk,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=max_input_tokens,
            )
            enc = {k: v.to(device) for k, v in enc.items()}
            try:
                gen = cur_model.generate(
                    **enc,
                    max_new_tokens=max_new_tokens,
                    do_sample=False,
                    pad_token_id=tok.pad_token_id,
                    eos_token_id=tok.eos_token_id,
                )
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                # Fallback: run the chunk one-by-one rather than failing the job.
                gen_rows = []
                for single in chunk:
                    one = tok(
                        [single],
                        return_tensors="pt",
                        padding=True,
                        truncation=True,
                        max_length=max_input_tokens,
                    )
                    one = {k: v.to(device) for k, v in one.items()}
                    g = cur_model.generate(
                        **one,
                        max_new_tokens=max_new_tokens,
                        do_sample=False,
                        pad_token_id=tok.pad_token_id,
                        eos_token_id=tok.eos_token_id,
                    )
                    prompt_len = one["input_ids"].shape[1]
                    gen_rows.append(tok.decode(g[0][prompt_len:], skip_special_tokens=True))
                texts = gen_rows
            else:
                prompt_len = enc["input_ids"].shape[1]
                texts = tok.batch_decode(gen[:, prompt_len:], skip_special_tokens=True)
            for rec_id, text in zip(ids[i : i + batch_size], texts):
                obj, st = extract_json_obj(text)
                parsed = normalize_pred(obj, st)
                outs.append({"id": rec_id, "raw": text, "model": tag, **parsed})
            done = min(i + batch_size, n)
            if done == n or done % (batch_size * 8) == 0 or i == 0:
                elapsed = time.time() - t0
                rate = done / elapsed if elapsed else 0
                print(f"{tag}: {done}/{n} in {elapsed:.1f}s ({rate:.2f} ex/s)", flush=True)
        return outs

    out_dir = Path("/mnt/halo/teger-ft/eval")
    out_dir.mkdir(parents=True, exist_ok=True)

    passes: list[tuple[str, object, Path | None]] = []
    results: dict[str, dict] = {}

    print("pass zero-shot", flush=True)
    zs = generate_all(model, "zero_shot_qwen3_4b")
    results["zero_shot_qwen3_4b"] = _score_and_write(golds, zs, out_dir / "metrics_zero_shot.json")

    ckpt_306 = Path(CKPT_ROOT) / "checkpoint-306"
    ckpt_300 = Path(CKPT_ROOT) / "checkpoint-300"
    if not ckpt_306.exists():
        raise FileNotFoundError(f"missing {ckpt_306}")

    print("loading adapter checkpoint-306", flush=True)
    model = PeftModel.from_pretrained(model, str(ckpt_306), adapter_name="ckpt306")
    model.set_adapter("ckpt306")
    p306 = generate_all(model, "lora_ckpt306")
    results["lora_ckpt306"] = _score_and_write(golds, p306, out_dir / "metrics_lora_ckpt306.json")

    if ckpt_300.exists():
        print("loading adapter checkpoint-300", flush=True)
        model.load_adapter(str(ckpt_300), adapter_name="ckpt300")
        model.set_adapter("ckpt300")
        p300 = generate_all(model, "lora_ckpt300")
        results["lora_ckpt300"] = _score_and_write(golds, p300, out_dir / "metrics_lora_ckpt300.json")
    else:
        results["lora_ckpt300"] = {"skipped": "checkpoint-300 not on volume"}

    summary = {
        "n_test": len(golds),
        "base_model": BASE_MODEL,
        "halo_image": IMAGE_TAG,
        "gpu": "H100",
        "batch_size": batch_size,
        "max_new_tokens": max_new_tokens,
        "elapsed_sec": round(time.time() - started, 1),
        "models": {},
    }
    for name, scored in results.items():
        if not isinstance(scored, dict) or "binary" not in scored:
            summary["models"][name] = scored
            continue
        b, fmt, tac = scored["binary"], scored["format"], scored["tactics"]
        summary["models"][name] = {
            "accuracy": b["accuracy"],
            "phish_precision": b["phish_precision"],
            "phish_recall": b["phish_recall"],
            "phish_f1": b["phish_f1"],
            "false_positive_rate_benign": b["false_positive_rate_benign"],
            "format_valid_rate": fmt["format_valid_rate"],
            "tactic_set_micro_f1": tac["tactic_set_micro"]["f1"],
            "tactic_set_sample_f1": tac["tactic_set_sample_f1"],
            "agent_threat_recall": {
                k: {"recall": v["recall"], "support": v["support"]}
                for k, v in (tac.get("agent_threat_recall") or {}).items()
            },
            "teger_gold_label_acc": (
                (scored.get("slices") or {}).get("teger_gold") or {}
            ).get("binary", {}).get("accuracy"),
        }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    volume.commit()
    return summary


@app.local_entrypoint()
def main(batch_size: int = 16) -> None:
    assert_credited_modal_workspace()
    reports = LOCAL_ROOT / "reports"
    reports.mkdir(exist_ok=True)
    print(f"held-out eval: 1x H100, batch_size={batch_size}, zero-shot + ckpt306 + ckpt300")
    out = run_heldout_eval.remote(batch_size=batch_size)
    (reports / "eval_modal_summary.json").write_text(json.dumps(out, indent=2))
    print("eval done:", json.dumps(out, indent=2))
