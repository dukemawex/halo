# Submission

## Track

- Track: ft-hf
- Model: Qwen/Qwen3-4B-Instruct-2507
- Category (optimization tracks): n/a
- Reference row (optimization tracks): n/a
- Best-use tracks: modal, firecrawl
- Team lead: @dukemawex
- Branch of the public fork that holds the final code: competition

## What changed and why

We added a Halo 1.3.0 LoRA SFT run (official Qwen3-4B recipe) that post-trains Qwen3-4B-Instruct-2507 as Teger, an explainable phishing and social-engineering detector. The model returns compact JSON with a phish/benign label, a 17-tactic taxonomy that includes agent-targeted threats, and a short evidence-based explanation. Round 3 keeps the full weak-labeled public mix, upweights a smaller gold set, and shortens target explanations so outputs do not truncate. This is detection only; it is not an exploit or red-team generator.

## Result

Headline: binary phish F1 on the frozen original held-out test (n=3,243), 1× H100, greedy decoding, max_new_tokens=768, one run (repeats=1, seed 42 for the dataset build). Untuned base model 0.8563 F1; this adapter 0.9753 F1. Benign FPR 0.1662 → 0.0103; tactic-set micro-F1 0.1331 → 0.6989; JSON valid rate 0.9963 → 1.0. On gold_test_r2 (n=132) F1 0.9577 → 0.9767. On a 25-item general probe, accuracy 0.96 → 0.92 (23/25).

## How to reproduce

```bash
modal run teger-ft/train_modal.py --phase r3
```

Needs 1× H100, Halo 1.3.0, and the published dataset `duke01/teger-phishing-r3`. The R3 training run took about 21 minutes after model load (1,241 s). The published adapter is `duke01/teger-qwen3-4b-phishing-lora`. Config: `teger-ft/configs/sft-qwen3-4b-lora-r3.yaml`.

## What it builds on

Qwen3-4B-Instruct-2507; Halo / whitehalo 1.3.0; ealvaradob/phishing-dataset; darkknight25/phishing_benign_email_dataset; databricks/databricks-dolly-15k (CC-BY-SA-3.0, 400-row slice). Same entries as `builds_on` in `submission.yaml`.

## Limits

Weak labels on the large corpora are imperfect. gold_test_r2 benign FPR is 2/24. Agent-threat support on the original test is small. The general probe is tiny and the base model is one point ahead. Eval was a single greedy run, not three seeds. English-centric. Not a mail gateway. Do not use it to write phishing or exploits.

This commit has `final_review: false` because the public writeup URL and the X post URL are not live yet (drafts are in the project drafts folder). They must be added, and `final_review` set to true, in a later commit before the cutoff.

## Acknowledgment

- Rules read and accepted by: @dukemawex, 2026-12-02
