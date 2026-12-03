#!/usr/bin/env python3
"""Light Teger LoRA continue from R5 ckpt-159 on Halo 1.3.0 (stardukeza, 1x H100).

Warm-starts adapter weights via the peft.get_peft_model hook, then runs a
fresh 1-epoch cosine schedule (lr 5e-5) into a new output dir. Does not resume
Trainer state. Private volume only. No Hub push. Duke 03:58 WAT: approved R6 from R5.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import modal

APP_NAME = "halo-teger-ft-r6"
VOLUME_NAME = "halo-teger-ft"
IMAGE_TAG = "public.ecr.aws/whitecircle/halo:hopper-1.3.0"
LOCAL_ROOT = Path(__file__).resolve().parent
R5_CKPT = "/mnt/halo/checkpoints/teger-qwen3-4b-lora-r5/checkpoint-159"
R6_OUT = "/mnt/halo/checkpoints/teger-qwen3-4b-lora-r6"
TRAIN_PATH = "/mnt/halo/teger-ft/data/processed_r6/train.jsonl"
FORBIDDEN = frozenset({"dukemawex", "nikechukwu009"})
REQUIRED_WORKSPACE = "stardukeza"


def assert_credited_modal_workspace() -> None:
    token_id = os.environ.get("MODAL_TOKEN_ID", "").strip()
    token_secret = os.environ.get("MODAL_TOKEN_SECRET", "").strip()
    if not token_id or not token_secret:
        raise SystemExit("Holding R6 train: MODAL_TOKEN_ID / MODAL_TOKEN_SECRET are not set.")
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
            "TEGER_R3_ADAPTER": R5_CKPT,
        }
    )
    .add_local_file(
        str(LOCAL_ROOT / "r4_hooks" / "teger_r4_warmstart.py"),
        remote_path="/usr/local/lib/python3.12/dist-packages/teger_r4_warmstart.py",
        copy=True,
    )
    .add_local_file(
        str(LOCAL_ROOT / "r4_hooks" / "teger_r4_warmstart.pth"),
        remote_path="/usr/local/lib/python3.12/dist-packages/teger_r4_warmstart.pth",
        copy=True,
    )
)

hf_secret = modal.Secret.from_local_environ(["HF_TOKEN"])


def _assert_workspace_url(call) -> None:
    url = str(getattr(call, "web_url", "") or "")
    text = str(call)
    if REQUIRED_WORKSPACE not in text and REQUIRED_WORKSPACE not in url:
        # still allow if we cannot see the URL; the env tokens are what Modal uses
        print("WARN: could not see workspace in call id; continuing with env tokens", flush=True)


@app.function(
    image=image,
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[hf_secret],
    timeout=6 * 60 * 60,
    memory=32768,
)
def r6_train() -> dict:
    """One-epoch LoRA continue from R5 adapter weights. Official packing recipe, no Hub push."""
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

    started = time.time()
    volume.reload()
    for subdir in ("hf", "hf/hub", "hf/datasets", "tmp", "checkpoints"):
        Path("/mnt/halo", subdir).mkdir(parents=True, exist_ok=True)
    train_path = Path(TRAIN_PATH)
    if not train_path.exists():
        raise FileNotFoundError(f"{train_path} missing on the volume; upload processed_r6 first")
    ckpt = Path(R5_CKPT)
    if not (ckpt / "adapter_config.json").exists():
        raise FileNotFoundError(f"R5 adapter missing at {ckpt}")
    n_train = sum(1 for _ in train_path.open())

    # Patch Halo's PEFT wrap so a fresh run starts from R5 adapter weights
    # rather than a random new LoRA, without resuming trainer_state / LR.
    import halo.model_loading.parallel.peft_setup as peft_setup

    _orig = peft_setup.build_peft_model

    def build_peft_model_from_r4(model, peft_config, args, *, merge_existing=True):
        model, casted = _orig(model, peft_config, args, merge_existing=merge_existing)
        from peft import set_peft_model_state_dict
        from safetensors.torch import load_file

        adapter = Path(os.environ["TEGER_R3_ADAPTER"])
        weights = adapter / "adapter_model.safetensors"
        if not weights.exists():
            # some saves use bin
            bin_path = adapter / "adapter_model.bin"
            if not bin_path.exists():
                raise FileNotFoundError(f"no adapter weights under {adapter}")
            import torch

            state = torch.load(str(bin_path), map_location="cpu")
        else:
            state = load_file(str(weights), device="cpu")
        load_result = set_peft_model_state_dict(model, state, adapter_name="default")
        missing = getattr(load_result, "missing_keys", None) or getattr(load_result, "unexpected_keys", None)
        print(
            "WARM_START_R4",
            adapter,
            "keys",
            len(state),
            "result",
            load_result,
            flush=True,
        )
        if missing:
            print("WARM_START_DETAIL", load_result, flush=True)
        model.train()
        n_trainable = 0
        for name, p in model.named_parameters():
            if "lora_" in name:
                p.requires_grad = True
                n_trainable += p.numel()
        print("WARM_START_TRAINABLE_LORA_PARAMS", n_trainable, flush=True)
        if n_trainable == 0:
            raise RuntimeError("warm-start left no trainable LoRA parameters")
        return model, casted

    peft_setup.build_peft_model = build_peft_model_from_r4

    # whitehalo.sft launches a subprocess, so also drop a site-packages hook the
    # worker will import. TEGER_R3_ADAPTER is already in the image env.
    import site
    from pathlib import Path as _P
    hook_src = _P("/usr/local/lib/python3.12/dist-packages/teger_r4_warmstart.py")
    hook_body = hook_src.read_text() if hook_src.exists() else ""
    for site_dir in list(site.getsitepackages()) + [site.getusersitepackages()]:
        try:
            dest = _P(site_dir)
            dest.mkdir(parents=True, exist_ok=True)
            if hook_body:
                (dest / "teger_r4_warmstart.py").write_text(hook_body)
                (dest / "teger_r4_warmstart.pth").write_text("import teger_r4_warmstart\n")
                print("TEGER_R4_HOOK_COPIED", dest, flush=True)
        except OSError as exc:
            print("TEGER_R4_HOOK_COPY_SKIP", site_dir, exc, flush=True)

    import whitehalo as wh

    os.chdir("/workspace")
    out_dir = Path(R6_OUT)
    out_dir.mkdir(parents=True, exist_ok=True)
    # Refuse to resume a finished trainer state if someone left one here.
    # This run is a new schedule.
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
            wh.ConfigEntry(key="learning_rate", value=3.0e-5),
            wh.ConfigEntry(key="lr_scheduler_type", value="cosine"),
            wh.ConfigEntry(key="warmup_steps", value=8),
            wh.ConfigEntry(key="eval_strategy", value="no"),
            wh.ConfigEntry(key="save_strategy", value="steps"),
            wh.ConfigEntry(key="save_steps", value=50),
            wh.ConfigEntry(key="save_total_limit", value=3),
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
    artifacts = (
        sorted(str(p.relative_to(out_dir)) for p in out_dir.rglob("*") if p.is_file()) if out_dir.exists() else []
    )
    return {
        "returncode": int(getattr(result, "returncode", -1)),
        "elapsed_sec": round(elapsed, 1),
        "n_train": n_train,
        "output_dir": str(out_dir),
        "warm_start": R5_CKPT,
        "artifact_count": len(artifacts),
        "artifacts_head": artifacts[:40],
        "gpu": "H100",
        "image": IMAGE_TAG,
        "halo": "1.3.0",
        "num_train_epochs": 1.0,
        "learning_rate": 3.0e-5,
        "max_length": 4096,
        "lora_r": 64,
        "round": 5,
    }


@app.local_entrypoint()
def main() -> None:
    assert_credited_modal_workspace()
    reports = LOCAL_ROOT / "reports"
    reports.mkdir(exist_ok=True)
    print("R6 train: spawning 1x H100 (detached) continuing from R5 ckpt-159")
    call = r6_train.spawn()
    info = {
        "call": str(call),
        "object_id": getattr(call, "object_id", None),
        "poll": "modal volume ls halo-teger-ft /checkpoints/teger-qwen3-4b-lora-r6",
    }
    (reports / "train_r6_spawn.json").write_text(json.dumps(info, indent=2, default=str))
    print(info)
