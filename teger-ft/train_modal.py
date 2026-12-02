"""Halo 1.3.0 Qwen3-4B LoRA training on Modal (H100). Private volume only. No Hub push."""
from __future__ import annotations

import json
import os
from pathlib import Path

import modal

APP_NAME = "halo-teger-ft-smoke"
VOLUME_NAME = "halo-teger-ft"
IMAGE_TAG = "public.ecr.aws/whitecircle/halo:hopper-1.3.0"
LOCAL_ROOT = Path(__file__).resolve().parent

FORBIDDEN_MODAL_PROFILES = frozenset({"dukemawex", "nikechukwu009"})


def assert_credited_modal_workspace() -> None:
    """Halo competition credits are not on dukemawex or nikechukwu009.

    Only run when MODAL_TOKEN_ID and MODAL_TOKEN_SECRET for the credited
    workspace are in the environment. Those env tokens are what Modal will use.
    """
    token_id = os.environ.get("MODAL_TOKEN_ID", "").strip()
    token_secret = os.environ.get("MODAL_TOKEN_SECRET", "").strip()
    if not token_id or not token_secret:
        raise SystemExit(
            "Holding the Modal smoke run: MODAL_TOKEN_ID and MODAL_TOKEN_SECRET "
            "are not set. Do not use the dukemawex or nikechukwu009 Modal profiles; "
            "those workspaces do not hold the Halo credits."
        )
    profile = os.environ.get("MODAL_PROFILE", "").strip()
    if profile in FORBIDDEN_MODAL_PROFILES:
        raise SystemExit(
            f"Refusing to run with MODAL_PROFILE={profile}. Halo credits are not "
            "on dukemawex or nikechukwu009."
        )



app = modal.App(APP_NAME)

volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True, version=2)

image = (
    modal.Image.from_registry(IMAGE_TAG)
    .entrypoint([])
    .run_commands(
        "pip install --upgrade 'typing_extensions>=4.14' 'aiohttp>=3.12' 'whitehalo==1.3.0'"
    )
    .env(
        {
            "PYTHONPATH": "/workspace",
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
)

hf_secret = modal.Secret.from_local_environ(["HF_TOKEN"])


@app.function(
    image=image,
    volumes={"/mnt/halo": volume},
    secrets=[hf_secret],
    timeout=90 * 60,
    memory=8192,
    cpu=4,
)
def prefetch() -> dict:
    """Pull the Halo image (CPU) and cache Qwen3-4B-Instruct-2507 on the volume."""
    from huggingface_hub import snapshot_download

    for subdir in ("hf", "hf/hub", "hf/datasets", "tmp", "checkpoints", "teger-ft/data/smoke"):
        Path("/mnt/halo", subdir).mkdir(parents=True, exist_ok=True)
    smoke_src = Path("/opt/teger-smoke")
    dest = Path("/mnt/halo/teger-ft/data/smoke")
    for src in smoke_src.glob("*.jsonl"):
        target = dest / src.name
        target.write_bytes(src.read_bytes())
    n_train = sum(1 for _ in (dest / "train.jsonl").open()) if (dest / "train.jsonl").exists() else 0
    snapshot_download(
        repo_id="Qwen/Qwen3-4B-Instruct-2507",
        cache_dir="/mnt/halo/hf/hub",
    )
    volume.commit()
    return {"status": "ok", "smoke_train_rows": n_train, "model": "Qwen/Qwen3-4B-Instruct-2507"}


@app.function(
    image=image,
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[hf_secret],
    timeout=45 * 60,
    memory=32768,
)
def smoke_train() -> dict:
    """Eight-step LoRA SFT to prove the Halo 1.3.0 pipeline on our JSONL."""
    import os
    import time
    from pathlib import Path

    import whitehalo as wh

    started = time.time()
    volume.reload()
    for subdir in ("hf", "hf/hub", "hf/datasets", "tmp", "checkpoints"):
        Path("/mnt/halo", subdir).mkdir(parents=True, exist_ok=True)
    train_path = Path("/mnt/halo/teger-ft/data/smoke/train.jsonl")
    if not train_path.exists():
        # fallback to the copy baked into the image
        src = Path("/opt/teger-smoke/train.jsonl")
        train_path.parent.mkdir(parents=True, exist_ok=True)
        train_path.write_bytes(src.read_bytes())
    n_train = sum(1 for _ in train_path.open())
    os.chdir("/workspace")
    out_dir = Path("/mnt/halo/checkpoints/teger-qwen3-4b-lora-smoke")
    cfg = wh.InlineConfig(
        model_name_or_path="Qwen/Qwen3-4B-Instruct-2507",
        output_dir=out_dir,
        dataset=(str(train_path),),
        extra=(
            wh.ConfigEntry(key="conversation_field", value="messages"),
            wh.ConfigEntry(key="assistant_message_template", value="<|im_start|>assistant\n"),
            wh.ConfigEntry(key="use_peft", value=True),
            wh.ConfigEntry(key="lora_r", value=64),
            wh.ConfigEntry(key="lora_alpha", value=128),
            wh.ConfigEntry(key="per_device_train_batch_size", value=2),
            wh.ConfigEntry(key="gradient_accumulation_steps", value=2),
            wh.ConfigEntry(key="max_steps", value=8),
            wh.ConfigEntry(key="max_length", value=2048),
            wh.ConfigEntry(key="packing", value=True),
            wh.ConfigEntry(key="learning_rate", value=1.0e-4),
            wh.ConfigEntry(key="lr_scheduler_type", value="cosine"),
            wh.ConfigEntry(key="warmup_steps", value=0),
            wh.ConfigEntry(key="eval_strategy", value="no"),
            wh.ConfigEntry(key="save_strategy", value="steps"),
            wh.ConfigEntry(key="save_steps", value=8),
            wh.ConfigEntry(key="save_total_limit", value=1),
            wh.ConfigEntry(key="save_only_model", value=True),
            wh.ConfigEntry(key="logging_steps", value=1),
            wh.ConfigEntry(key="logging_first_step", value=True),
            wh.ConfigEntry(key="report_to", value="none"),
            wh.ConfigEntry(key="dataloader_num_workers", value=2),
            wh.ConfigEntry(key="push_to_hub", value=False),
        ),
    )
    result = wh.sft(cfg)
    volume.commit()
    elapsed = time.time() - started
    artifacts = sorted(str(p.relative_to(out_dir)) for p in out_dir.rglob("*") if p.is_file()) if out_dir.exists() else []
    return {
        "returncode": int(getattr(result, "returncode", -1)),
        "elapsed_sec": round(elapsed, 1),
        "n_train": n_train,
        "output_dir": str(out_dir),
        "artifact_count": len(artifacts),
        "artifacts_head": artifacts[:30],
        "gpu": "H100",
        "image": IMAGE_TAG,
        "halo": "1.3.0",
        "max_steps": 8,
    }



@app.function(
    image=image,
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[hf_secret],
    timeout=8 * 60 * 60,
    memory=32768,
)
def full_train() -> dict:
    """Two-epoch LoRA SFT on the full Teger train split. Official Qwen3-4B recipe."""
    import os
    import time
    from pathlib import Path

    import whitehalo as wh

    started = time.time()
    volume.reload()
    for subdir in ("hf", "hf/hub", "hf/datasets", "tmp", "checkpoints"):
        Path("/mnt/halo", subdir).mkdir(parents=True, exist_ok=True)
    train_path = Path("/mnt/halo/teger-ft/data/processed/train.jsonl")
    if not train_path.exists():
        raise FileNotFoundError(
            f"{train_path} is missing on the volume; upload processed/train.jsonl first"
        )
    n_train = sum(1 for _ in train_path.open())
    os.chdir("/workspace")
    out_dir = Path("/mnt/halo/checkpoints/teger-qwen3-4b-lora-full")
    cfg = wh.InlineConfig(
        model_name_or_path="Qwen/Qwen3-4B-Instruct-2507",
        output_dir=out_dir,
        dataset=(str(train_path),),
        extra=(
            wh.ConfigEntry(key="conversation_field", value="messages"),
            wh.ConfigEntry(key="assistant_message_template", value="<|im_start|>assistant\n"),
            wh.ConfigEntry(key="use_peft", value=True),
            wh.ConfigEntry(key="lora_r", value=64),
            wh.ConfigEntry(key="lora_alpha", value=128),
            wh.ConfigEntry(
                key="lora_target_modules",
                value=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
            ),
            wh.ConfigEntry(key="per_device_train_batch_size", value=4),
            wh.ConfigEntry(key="gradient_accumulation_steps", value=4),
            wh.ConfigEntry(key="num_train_epochs", value=2.0),
            wh.ConfigEntry(key="max_length", value=4096),
            wh.ConfigEntry(key="packing", value=True),
            wh.ConfigEntry(key="learning_rate", value=1.0e-4),
            wh.ConfigEntry(key="lr_scheduler_type", value="cosine"),
            wh.ConfigEntry(key="warmup_steps", value=32),
            wh.ConfigEntry(key="eval_strategy", value="no"),
            wh.ConfigEntry(key="save_strategy", value="steps"),
            wh.ConfigEntry(key="save_steps", value=100),
            wh.ConfigEntry(key="save_total_limit", value=2),
            wh.ConfigEntry(key="save_only_model", value=True),
            wh.ConfigEntry(key="logging_steps", value=5),
            wh.ConfigEntry(key="logging_first_step", value=True),
            wh.ConfigEntry(key="report_to", value="none"),
            wh.ConfigEntry(key="dataloader_num_workers", value=4),
            wh.ConfigEntry(key="push_to_hub", value=False),
        ),
    )
    result = wh.sft(cfg)
    volume.commit()
    elapsed = time.time() - started
    artifacts = sorted(str(p.relative_to(out_dir)) for p in out_dir.rglob("*") if p.is_file()) if out_dir.exists() else []
    return {
        "returncode": int(getattr(result, "returncode", -1)),
        "elapsed_sec": round(elapsed, 1),
        "n_train": n_train,
        "output_dir": str(out_dir),
        "artifact_count": len(artifacts),
        "artifacts_head": artifacts[:40],
        "gpu": "H100",
        "image": IMAGE_TAG,
        "halo": "1.3.0",
        "num_train_epochs": 2.0,
        "max_length": 4096,
        "lora_r": 64,
    }



@app.function(
    image=image,
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[hf_secret],
    timeout=6 * 60 * 60,
    memory=32768,
)
def r2_train() -> dict:
    """One-epoch LoRA SFT on the round-2 mix. Official Qwen3-4B recipe, no Hub push."""
    import os
    import time
    from pathlib import Path

    import whitehalo as wh

    started = time.time()
    volume.reload()
    for subdir in ("hf", "hf/hub", "hf/datasets", "tmp", "checkpoints"):
        Path("/mnt/halo", subdir).mkdir(parents=True, exist_ok=True)
    train_path = Path("/mnt/halo/teger-ft/data/processed_r2/train.jsonl")
    if not train_path.exists():
        raise FileNotFoundError(f"{train_path} missing on the volume; upload processed_r2 first")
    n_train = sum(1 for _ in train_path.open())
    os.chdir("/workspace")
    out_dir = Path("/mnt/halo/checkpoints/teger-qwen3-4b-lora-r2")
    cfg = wh.InlineConfig(
        model_name_or_path="Qwen/Qwen3-4B-Instruct-2507",
        output_dir=out_dir,
        dataset=(str(train_path),),
        extra=(
            wh.ConfigEntry(key="conversation_field", value="messages"),
            wh.ConfigEntry(key="assistant_message_template", value="<|im_start|>assistant\n"),
            wh.ConfigEntry(key="use_peft", value=True),
            wh.ConfigEntry(key="lora_r", value=64),
            wh.ConfigEntry(key="lora_alpha", value=128),
            wh.ConfigEntry(
                key="lora_target_modules",
                value=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
            ),
            wh.ConfigEntry(key="per_device_train_batch_size", value=4),
            wh.ConfigEntry(key="gradient_accumulation_steps", value=4),
            wh.ConfigEntry(key="num_train_epochs", value=1.0),
            wh.ConfigEntry(key="max_length", value=4096),
            wh.ConfigEntry(key="packing", value=True),
            wh.ConfigEntry(key="learning_rate", value=8.0e-5),
            wh.ConfigEntry(key="lr_scheduler_type", value="cosine"),
            wh.ConfigEntry(key="warmup_steps", value=8),
            wh.ConfigEntry(key="eval_strategy", value="no"),
            wh.ConfigEntry(key="save_strategy", value="steps"),
            wh.ConfigEntry(key="save_steps", value=80),
            wh.ConfigEntry(key="save_total_limit", value=2),
            wh.ConfigEntry(key="save_only_model", value=True),
            wh.ConfigEntry(key="logging_steps", value=5),
            wh.ConfigEntry(key="logging_first_step", value=True),
            wh.ConfigEntry(key="report_to", value="none"),
            wh.ConfigEntry(key="dataloader_num_workers", value=4),
            wh.ConfigEntry(key="push_to_hub", value=False),
        ),
    )
    result = wh.sft(cfg)
    volume.commit()
    elapsed = time.time() - started
    artifacts = sorted(str(p.relative_to(out_dir)) for p in out_dir.rglob("*") if p.is_file()) if out_dir.exists() else []
    return {
        "returncode": int(getattr(result, "returncode", -1)),
        "elapsed_sec": round(elapsed, 1),
        "n_train": n_train,
        "output_dir": str(out_dir),
        "artifact_count": len(artifacts),
        "artifacts_head": artifacts[:40],
        "gpu": "H100",
        "image": IMAGE_TAG,
        "halo": "1.3.0",
        "num_train_epochs": 1.0,
        "learning_rate": 8.0e-5,
        "max_length": 4096,
        "lora_r": 64,
        "round": 2,
    }



@app.function(
    image=image,
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[hf_secret],
    timeout=6 * 60 * 60,
    memory=32768,
)
def r3_train() -> dict:
    """Two-epoch LoRA SFT on the round-3 mix. Official Qwen3-4B recipe, no Hub push."""
    import os
    import tempfile
    import time
    from pathlib import Path

    tmp = Path("/mnt/halo/tmp")
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(tmp)
    os.environ["TMP"] = str(tmp)
    os.environ["TEMP"] = str(tmp)
    tempfile.tempdir = str(tmp)

    import whitehalo as wh

    started = time.time()
    volume.reload()
    for subdir in ("hf", "hf/hub", "hf/datasets", "tmp", "checkpoints"):
        Path("/mnt/halo", subdir).mkdir(parents=True, exist_ok=True)
    train_path = Path("/mnt/halo/teger-ft/data/processed_r3/train.jsonl")
    if not train_path.exists():
        raise FileNotFoundError(f"{train_path} missing on the volume; upload processed_r3 first")
    n_train = sum(1 for _ in train_path.open())
    os.chdir("/workspace")
    out_dir = Path("/mnt/halo/checkpoints/teger-qwen3-4b-lora-r3")
    cfg = wh.InlineConfig(
        model_name_or_path="Qwen/Qwen3-4B-Instruct-2507",
        output_dir=out_dir,
        dataset=(str(train_path),),
        extra=(
            wh.ConfigEntry(key="conversation_field", value="messages"),
            wh.ConfigEntry(key="assistant_message_template", value="<|im_start|>assistant\n"),
            wh.ConfigEntry(key="use_peft", value=True),
            wh.ConfigEntry(key="lora_r", value=64),
            wh.ConfigEntry(key="lora_alpha", value=128),
            wh.ConfigEntry(
                key="lora_target_modules",
                value=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
            ),
            wh.ConfigEntry(key="per_device_train_batch_size", value=4),
            wh.ConfigEntry(key="gradient_accumulation_steps", value=4),
            wh.ConfigEntry(key="num_train_epochs", value=2.0),
            wh.ConfigEntry(key="max_length", value=4096),
            wh.ConfigEntry(key="packing", value=True),
            wh.ConfigEntry(key="learning_rate", value=1.0e-4),
            wh.ConfigEntry(key="lr_scheduler_type", value="cosine"),
            wh.ConfigEntry(key="warmup_steps", value=32),
            wh.ConfigEntry(key="eval_strategy", value="no"),
            wh.ConfigEntry(key="save_strategy", value="steps"),
            wh.ConfigEntry(key="save_steps", value=100),
            wh.ConfigEntry(key="save_total_limit", value=2),
            wh.ConfigEntry(key="save_only_model", value=True),
            wh.ConfigEntry(key="logging_steps", value=5),
            wh.ConfigEntry(key="logging_first_step", value=True),
            wh.ConfigEntry(key="report_to", value="none"),
            wh.ConfigEntry(key="dataloader_num_workers", value=4),
            wh.ConfigEntry(key="push_to_hub", value=False),
        ),
    )
    result = wh.sft(cfg)
    volume.commit()
    elapsed = time.time() - started
    artifacts = sorted(str(p.relative_to(out_dir)) for p in out_dir.rglob("*") if p.is_file()) if out_dir.exists() else []
    return {
        "returncode": int(getattr(result, "returncode", -1)),
        "elapsed_sec": round(elapsed, 1),
        "n_train": n_train,
        "output_dir": str(out_dir),
        "artifact_count": len(artifacts),
        "artifacts_head": artifacts[:40],
        "gpu": "H100",
        "image": IMAGE_TAG,
        "halo": "1.3.0",
        "num_train_epochs": 2.0,
        "learning_rate": 1.0e-4,
        "max_length": 4096,
        "lora_r": 64,
        "round": 3,
    }


@app.local_entrypoint()
def main(phase: str = "all") -> None:
    assert_credited_modal_workspace()
    reports = LOCAL_ROOT / "reports"
    reports.mkdir(exist_ok=True)
    if phase in {"prefetch", "all"}:
        print("prefetch: caching Halo image + Qwen3-4B on CPU")
        pre = prefetch.remote()
        (reports / "modal_prefetch.json").write_text(json.dumps(pre, indent=2))
        print("prefetch done:", pre)
    if phase in {"smoke", "all"}:
        print("smoke: 8-step LoRA SFT on 1x H100")
        out = smoke_train.remote()
        (reports / "modal_smoke.json").write_text(json.dumps(out, indent=2))
        print("smoke done:", out)
        if int(out.get("returncode", 1)) != 0:
            raise SystemExit(f"smoke training failed: {out}")
    if phase == "full":
        print("full: 2-epoch LoRA SFT on 1x H100 (eval disabled during train; no Hub push)")
        out = full_train.remote()
        (reports / "modal_full.json").write_text(json.dumps(out, indent=2))
        print("full done:", out)
        if int(out.get("returncode", 1)) != 0:
            raise SystemExit(f"full training failed: {out}")
    if phase == "r2":
        print("r2: 1-epoch LoRA SFT on 1x H100 (round-2 mix; no Hub push)")
        out = r2_train.remote()
        (reports / "modal_r2.json").write_text(json.dumps(out, indent=2))
        print("r2 done:", out)
        if int(out.get("returncode", 1)) != 0:
            raise SystemExit(f"r2 training failed: {out}")
    if phase == "r3":
        print("r3: 2-epoch LoRA SFT on 1x H100 (round-3 mix; no Hub push)")
        out = r3_train.remote()
        (reports / "modal_r3.json").write_text(json.dumps(out, indent=2))
        print("r3 done:", out)
        if int(out.get("returncode", 1)) != 0:
            raise SystemExit(f"r3 training failed: {out}")
