#!/usr/bin/env python3
"""Score ood_hard on R3, R1, and zero-shot (stardukeza, 1x H100, detach)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import modal

APP_NAME = "halo-teger-ft-eval-ood-hard"
VOLUME_NAME = "halo-teger-ft"
IMAGE_TAG = "public.ecr.aws/whitecircle/halo:hopper-1.3.0"
LOCAL_ROOT = Path(__file__).resolve().parent
BASE_MODEL = "Qwen/Qwen3-4B-Instruct-2507"
CKPT_R1 = "/mnt/halo/checkpoints/teger-qwen3-4b-lora-full/checkpoint-306"
CKPT_R3 = "/mnt/halo/checkpoints/teger-qwen3-4b-lora-r3"
FORBIDDEN = frozenset({"dukemawex", "nikechukwu009"})
GOLD_LOCAL = LOCAL_ROOT / "data" / "ood_hard" / "ood_hard.raw.jsonl"


def assert_credited_modal_workspace() -> None:
    token_id = os.environ.get("MODAL_TOKEN_ID", "").strip()
    token_secret = os.environ.get("MODAL_TOKEN_SECRET", "").strip()
    if not token_id or not token_secret:
        raise SystemExit("Holding ood_hard eval: MODAL_TOKEN_ID / MODAL_TOKEN_SECRET are not set.")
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
            "HF_HOME": "/mnt/halo/hf",
            "HF_HUB_CACHE": "/mnt/halo/hf/hub",
            "TRANSFORMERS_CACHE": "/mnt/halo/hf/hub",
            "TMPDIR": "/mnt/halo/tmp",
            "WANDB_DISABLED": "true",
            "HF_HUB_DISABLE_PROGRESS_BARS": "1",
        }
    )
    .add_local_file(str(LOCAL_ROOT / "taxonomy.py"), remote_path="/opt/teger-ft/taxonomy.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "schema.py"), remote_path="/opt/teger-ft/schema.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "metrics.py"), remote_path="/opt/teger-ft/eval/metrics.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "run_judge_eval.py"), remote_path="/opt/teger-ft/eval/run_judge_eval.py", copy=True)
    .add_local_file(str(LOCAL_ROOT / "eval" / "score_general.py"), remote_path="/opt/teger-ft/eval/score_general.py", copy=True)
    .add_local_file(str(GOLD_LOCAL), remote_path="/opt/teger-ft/eval/ood_hard.raw.jsonl", copy=True)
)

hf_secret = modal.Secret.from_local_environ(["HF_TOKEN"])


def _latest_ckpt(root: Path) -> Path:
    p = Path(root)
    if (p / "adapter_config.json").exists():
        return p
    ckpts = sorted(p.glob("checkpoint-*"), key=lambda x: int(x.name.split("-")[1]))
    if not ckpts:
        raise FileNotFoundError(f"no checkpoint under {root}")
    return ckpts[-1]


@app.function(
    image=image,
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[hf_secret],
    timeout=4 * 60 * 60,
    memory=32768,
)
def run_ood_hard_eval() -> dict:
    import shutil
    import subprocess
    import time

    started = time.time()
    volume.reload()
    out_root = Path("/mnt/halo/teger-ft/eval_ood_hard")
    out_root.mkdir(parents=True, exist_ok=True)
    # place gold where run_judge_eval --split ood_hard expects it
    dest_gold = Path("/opt/teger-ft/eval/ood_hard.jsonl")
    src = Path("/opt/teger-ft/eval/ood_hard.raw.jsonl")
    if not dest_gold.exists():
        shutil.copy(src, dest_gold)
    # also a copy the script can find: run_judge_eval looks for eval/ood_spamassassin style
    # We'll invoke with --split ood_hard after adding that alias, or pass as custom.
    # Fallback: write a tiny wrapper that uses the raw gold + SYSTEM_PROMPT via the existing ood path.
    # Easiest: copy to ood_hard.jsonl and call a one-off inline scorer if split is missing.
    script = "/opt/teger-ft/eval/run_judge_eval.py"
    results = {"runs": []}

    def commit(tag: str) -> None:
        (out_root / "progress.json").write_text(
            json.dumps({"tag": tag, "elapsed_sec": time.time() - started, "runs": results["runs"]}, indent=2, default=str)
        )
        volume.commit()
        print("committed", tag, flush=True)

    def run_one(model: str, dest: str) -> dict:
        out_dir = out_root / dest
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            sys.executable,
            script,
            "--model",
            model,
            "--dataset",
            "duke01/teger-phishing-r3",
            "--split",
            "ood_hard",
            "--output-dir",
            str(out_dir),
            "--seed",
            "42",
        ]
        print("RUN", " ".join(cmd), flush=True)
        t0 = time.time()
        proc = subprocess.run(cmd)
        rec = {"model": model, "dest": dest, "returncode": proc.returncode, "elapsed_sec": time.time() - t0}
        summary = out_dir / "summary.json"
        if summary.exists():
            rec["summary"] = json.loads(summary.read_text())
        rec["ok"] = proc.returncode == 0
        results["runs"].append(rec)
        print("OK" if rec["ok"] else "FAIL", dest, rec.get("summary", {}).get("summary"), flush=True)
        return rec

    r3 = str(_latest_ckpt(Path(CKPT_R3)))
    r1 = str(_latest_ckpt(Path(CKPT_R1)))
    print("using r3", r3, "r1", r1, flush=True)
    run_one(r3, "r3")
    commit("r3")
    run_one(r1, "r1")
    commit("r1")
    run_one(BASE_MODEL, "zero_shot")
    commit("zero_shot")
    results["elapsed_sec"] = time.time() - started
    results["ok"] = all(r.get("ok") for r in results["runs"])
    results["r3_ckpt"] = r3
    results["r1_ckpt"] = r1
    (out_root / "job_summary.json").write_text(json.dumps(results, indent=2, default=str))
    volume.commit()
    print("DONE", results["ok"], results["elapsed_sec"], flush=True)
    return results


@app.local_entrypoint()
def main() -> None:
    assert_credited_modal_workspace()
    if not GOLD_LOCAL.exists():
        raise SystemExit(f"missing {GOLD_LOCAL}; pack ood_hard first")
    reports = LOCAL_ROOT / "reports"
    reports.mkdir(exist_ok=True)
    print("ood_hard eval: spawning 1x H100 (detached)")
    call = run_ood_hard_eval.spawn()
    info = {"call": str(call), "poll": "modal volume ls halo-teger-ft /teger-ft/eval_ood_hard"}
    (reports / "eval_ood_hard_spawn.json").write_text(json.dumps(info, indent=2, default=str))
    print(info)
