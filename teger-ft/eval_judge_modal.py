#!/usr/bin/env python3
"""Verify the public judge eval path on Modal (stardukeza, 1x H100).

Loads only public Hugging Face artifacts (duke01 model + dataset). Writes
results to the halo-teger-ft volume. Spawned detached so the local client
can exit.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import modal

APP_NAME = "halo-teger-ft-judge-eval"
VOLUME_NAME = "halo-teger-ft"
IMAGE_TAG = "public.ecr.aws/whitecircle/halo:hopper-1.3.0"
LOCAL_ROOT = Path(__file__).resolve().parent
ADAPTER = "duke01/teger-qwen3-4b-phishing-lora"
BASE_MODEL = "Qwen/Qwen3-4B-Instruct-2507"
DATASET = "duke01/teger-phishing-r3"
FORBIDDEN = frozenset({"dukemawex", "nikechukwu009"})


def assert_credited_modal_workspace() -> None:
    token_id = os.environ.get("MODAL_TOKEN_ID", "").strip()
    token_secret = os.environ.get("MODAL_TOKEN_SECRET", "").strip()
    if not token_id or not token_secret:
        raise SystemExit("Holding judge eval: MODAL_TOKEN_ID / MODAL_TOKEN_SECRET are not set.")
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
            "PYTHONPATH": "/opt/teger-ft:/workspace",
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
    .add_local_file(str(LOCAL_ROOT / "taxonomy.py"), remote_path="/opt/teger-ft/taxonomy.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "schema.py"), remote_path="/opt/teger-ft/schema.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "metrics.py"), remote_path="/opt/teger-ft/eval/metrics.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "score_general.py"), remote_path="/opt/teger-ft/eval/score_general.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "run_judge_eval.py"), remote_path="/opt/teger-ft/eval/run_judge_eval.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "general_probe.jsonl"), remote_path="/opt/teger-ft/eval/general_probe.jsonl", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "general_standard.jsonl"), remote_path="/opt/teger-ft/eval/general_standard.jsonl", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "ood_spamassassin.jsonl"), remote_path="/opt/teger-ft/eval/ood_spamassassin.jsonl", copy=True)
)

hf_secret = modal.Secret.from_local_environ(["HF_TOKEN"])


@app.function(
    image=image,
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[hf_secret],
    timeout=6 * 60 * 60,
    memory=32768,
)
def run_judge_path() -> dict:
    import hashlib
    import subprocess
    import time

    started = time.time()
    volume.reload()
    out_root = Path("/mnt/halo/teger-ft/eval_judge")
    out_root.mkdir(parents=True, exist_ok=True)
    script = "/opt/teger-ft/eval/run_judge_eval.py"
    results: dict = {"runs": []}

    def commit(tag: str) -> None:
        (out_root / "progress.json").write_text(
            json.dumps(
                {
                    "tag": tag,
                    "elapsed_sec": time.time() - started,
                    "runs": results["runs"],
                },
                indent=2,
                default=str,
            )
        )
        volume.commit()
        print(f"committed {tag}", flush=True)

    def run_one(model: str, split: str, dest: str, max_samples: int | None = None, seed: int = 42) -> dict:
        out_dir = out_root / dest
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            sys.executable,
            script,
            "--model",
            model,
            "--dataset",
            DATASET,
            "--split",
            split,
            "--output-dir",
            str(out_dir),
            "--seed",
            str(seed),
        ]
        if max_samples is not None:
            cmd.extend(["--max-samples", str(max_samples)])
        print("RUN", " ".join(cmd), flush=True)
        t0 = time.time()
        proc = subprocess.run(cmd, capture_output=False)
        rec = {
            "model": model,
            "split": split,
            "dest": dest,
            "max_samples": max_samples,
            "seed": seed,
            "returncode": proc.returncode,
            "elapsed_sec": time.time() - t0,
        }
        summary_path = out_dir / "summary.json"
        if summary_path.exists():
            rec["summary"] = json.loads(summary_path.read_text())
        results["runs"].append(rec)
        if proc.returncode != 0:
            rec["ok"] = False
            print("FAILED", rec, flush=True)
        else:
            rec["ok"] = True
            print("OK", {k: rec[k] for k in rec if k != "summary"}, rec.get("summary", {}).get("summary"), flush=True)
        return rec

    # 1) Adapter smoke x3 (greedy identity check) — stands in for the 30-min run.command
    smoke_hashes = []
    for i in range(3):
        rec = run_one(ADAPTER, "test", f"r3_smoke_{i+1}", max_samples=32, seed=42)
        pred_path = out_root / f"r3_smoke_{i+1}" / "preds.jsonl"
        if pred_path.exists():
            smoke_hashes.append(hashlib.sha256(pred_path.read_bytes()).hexdigest())
        commit(f"r3_smoke_{i+1}")
    results["smoke_identity"] = {
        "n_runs": 3,
        "sha256": smoke_hashes,
        "all_identical": bool(smoke_hashes) and len(set(smoke_hashes)) == 1,
    }

    # 2) Official eval_command path: full original test + gold on the adapter
    run_one(ADAPTER, "test", "r3_test")
    commit("r3_test")
    run_one(ADAPTER, "gold_test_r2", "r3_gold")
    commit("r3_gold")

    # 3) General + OOD on the adapter
    run_one(ADAPTER, "general", "r3_general_probe")
    commit("r3_general_probe")
    run_one(ADAPTER, "general_standard", "r3_general_standard")
    commit("r3_general_standard")
    run_one(ADAPTER, "ood_spamassassin", "r3_ood")
    commit("r3_ood")

    # 4) Base model (zero-shot): smoke, gold, general, OOD (full original test already published)
    run_one(BASE_MODEL, "test", "base_smoke", max_samples=32)
    commit("base_smoke")
    run_one(BASE_MODEL, "gold_test_r2", "base_gold")
    commit("base_gold")
    run_one(BASE_MODEL, "general", "base_general_probe")
    commit("base_general_probe")
    run_one(BASE_MODEL, "general_standard", "base_general_standard")
    commit("base_general_standard")
    run_one(BASE_MODEL, "ood_spamassassin", "base_ood")
    commit("base_ood")

    results["elapsed_sec"] = time.time() - started
    results["ok"] = all(r.get("ok") for r in results["runs"])
    (out_root / "job_summary.json").write_text(json.dumps(results, indent=2, default=str))
    volume.commit()
    print("DONE", json.dumps({k: results[k] for k in results if k != "runs"}, default=str), flush=True)
    return results


@app.local_entrypoint()
def main() -> None:
    """Spawn the GPU judge-path job and exit immediately."""
    assert_credited_modal_workspace()
    reports = LOCAL_ROOT / "reports"
    reports.mkdir(exist_ok=True)
    print("judge-path eval: spawning 1x H100 against public HF artifacts")
    call = run_judge_path.spawn()
    info = {
        "call": str(call),
        "poll": "modal volume ls halo-teger-ft /teger-ft/eval_judge",
        "adapter": ADAPTER,
        "dataset": DATASET,
    }
    (reports / "eval_judge_spawn.json").write_text(json.dumps(info, indent=2, default=str))
    print("spawned; local entrypoint exiting. Poll volume /teger-ft/eval_judge and app logs.")
    print(info)
