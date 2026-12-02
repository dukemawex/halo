# Teger Halo ft-hf code (round 3)

Training and evaluation code for [duke01/teger-qwen3-4b-phishing-lora](https://huggingface.co/duke01/teger-qwen3-4b-phishing-lora), a defensive phishing / social-engineering detector. Fine-tuned with **Halo `whitehalo==1.3.0`** (official Qwen3-4B LoRA recipe) on 1× H100.

- Dataset: [duke01/teger-phishing-r3](https://huggingface.co/datasets/duke01/teger-phishing-r3)
- This directory lives in the public fork [dukemawex/halo](https://github.com/dukemawex/halo) on the `competition` branch.

Do not commit API tokens. Modal / OpenAI / Firecrawl / HF credentials must come from the environment. Intended use is detection only.

## Train (Modal, stardukeza / Halo credits)

```bash
# after uploading processed train.jsonl to the halo-teger-ft volume
modal run teger-ft/train_modal.py --phase r3
```

Config: `configs/sft-qwen3-4b-lora-r3.yaml` (2 epochs, lr 1e-4, LoRA r=64, packing, max_length 4096).

## Data

```bash
python teger-ft/scripts/build_dataset_r3.py
```

Requires the R1 processed split and R2/R3 gold files. Full lineage is in `build_dataset.py` and the dataset card.

## Eval

Held-out metrics are reported in the model card. A Modal eval entrypoint is `eval_modal_r3.py` (`max_new_tokens=768`).
