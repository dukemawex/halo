"""Warm-start R3 LoRA weights after PEFT wraps a fresh adapter.

Halo SFT does not call build_peft_model; TRL's SFTTrainer calls peft.get_peft_model
from a peft_config. Hook that function. Also wrap Halo's build_peft_model for other paths.
Activated only when TEGER_R3_ADAPTER is set.
"""
from __future__ import annotations

import importlib.abc
import importlib.util
import os
import sys

_ADAPTER = os.environ.get("TEGER_R3_ADAPTER", "").strip()
_PATCHED = set()
_TARGETS = (
    "peft",
    "peft.mapping",
    "peft.peft_model",
    "halo.model_loading.parallel.peft_setup",
)


def _load_state():
    from pathlib import Path

    adapter = Path(os.environ.get("TEGER_R3_ADAPTER") or _ADAPTER)
    if not adapter.exists():
        raise FileNotFoundError(f"TEGER_R3_ADAPTER missing: {adapter}")
    weights = adapter / "adapter_model.safetensors"
    if weights.exists():
        from safetensors.torch import load_file

        state = load_file(str(weights), device="cpu")
    else:
        bin_path = adapter / "adapter_model.bin"
        if not bin_path.exists():
            raise FileNotFoundError(f"no adapter weights under {adapter}")
        import torch

        state = torch.load(str(bin_path), map_location="cpu")
    return adapter, state


def _apply_weights(model, tag: str):
    from peft import set_peft_model_state_dict

    adapter, state = _load_state()
    result = set_peft_model_state_dict(model, state, adapter_name="default")
    print("WARM_START_R3", tag, adapter, "keys", len(state), "result", result, flush=True)
    model.train()
    n_trainable = 0
    for name, p in model.named_parameters():
        if "lora_" in name:
            p.requires_grad = True
            n_trainable += int(p.numel())
    print("WARM_START_TRAINABLE_LORA_PARAMS", n_trainable, flush=True)
    if n_trainable == 0:
        raise RuntimeError("warm-start left no trainable LoRA parameters")
    return model


def _wrap_get_peft_model(mod, attr: str = "get_peft_model") -> None:
    key = f"{getattr(mod, '__name__', id(mod))}:{attr}"
    if key in _PATCHED:
        return
    fn = getattr(mod, attr, None)
    if not callable(fn) or getattr(fn, "_teger_r4_wrapped", False):
        return

    def wrapped(model, *args, **kwargs):
        out = fn(model, *args, **kwargs)
        # get_peft_model returns the PeftModel; build_peft_model returns (model, casted)
        if isinstance(out, tuple) and len(out) == 2:
            m, rest = out[0], out[1]
            m = _apply_weights(m, key)
            return m, rest
        return _apply_weights(out, key)

    wrapped._teger_r4_wrapped = True  # type: ignore[attr-defined]
    setattr(mod, attr, wrapped)
    _PATCHED.add(key)
    print("TEGER_R4_HOOK_INSTALLED", key, _ADAPTER, flush=True)


def _patch_module(mod) -> None:
    name = getattr(mod, "__name__", "")
    if name == "halo.model_loading.parallel.peft_setup":
        _wrap_get_peft_model(mod, "build_peft_model")
        _wrap_get_peft_model(mod, "get_peft_model")
    else:
        _wrap_get_peft_model(mod, "get_peft_model")


class _PostImportFinder:
    def __init__(self) -> None:
        self._loading = set()

    def find_spec(self, fullname, path, target=None):
        if fullname not in _TARGETS or fullname in self._loading:
            return None
        if any(fullname == k.split(":")[0] or k.startswith(fullname + ":") for k in _PATCHED) and fullname in sys.modules:
            return None
        self._loading.add(fullname)
        try:
            spec = importlib.util.find_spec(fullname)
        finally:
            self._loading.discard(fullname)
        if spec is None or spec.loader is None:
            return None
        orig_loader = spec.loader

        class _Loader(importlib.abc.Loader):
            def create_module(self, spec_):
                if hasattr(orig_loader, "create_module"):
                    return orig_loader.create_module(spec_)
                return None

            def exec_module(self, module):
                orig_loader.exec_module(module)
                _patch_module(module)

        spec.loader = _Loader()
        return spec


def install() -> None:
    if not _ADAPTER:
        return
    for name in list(_TARGETS):
        if name in sys.modules:
            _patch_module(sys.modules[name])
    if not any(isinstance(x, _PostImportFinder) for x in sys.meta_path):
        sys.meta_path.insert(0, _PostImportFinder())
        print("TEGER_R4_HOOK_WAITING", _ADAPTER, flush=True)


if _ADAPTER:
    install()
