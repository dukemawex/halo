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

We added a Halo 1.3.0 LoRA SFT run (official Qwen3-4B recipe) that post-trains Qwen3-4B-Instruct-2507 as Teger, an explainable phishing and social-engineering detector. The model returns compact JSON with a phish/benign label, tactics from a fixed taxonomy (including agent-targeted threats and optional vendor-neutral SOC slugs), and a short evidence-based explanation. Official judging still uses the original system prompt and the {label, tactics, explanation} contract.

Round 3 recovered official-test and hard-gold F1 but false-alarmed on official-looking African and non-English benign alerts (ood_hard FPR 49%). Round 4, warm-started from R3 ckpt-258, cut that FPR to 13% with official F1 still inside R3's CI. Round 5, warm-started from R4 ckpt-144, keeps that FPR cut, adds six defensive SOC-analysis skills, and is the submitted default (ckpt-159). R3 and R4 stay tagged on the model repo. This is detection only; it is not an exploit or red-team generator.

## Result

Headline: binary phish F1 on the frozen original held-out test (n=3,243), 1× H100, greedy decoding, max_new_tokens=768, one run (repeats=1, seed 42 for the dataset build). Untuned base model 0.8563 F1, 95% bootstrap CI [0.843, 0.870]; submitted R5 adapter 0.9785 F1 [0.9724, 0.9838], benign FPR 0.0114 [0.0068, 0.0163], tactic-set micro-F1 0.7035, JSON valid rate 1.0. Same-protocol comparison: R3 F1 0.9749 [0.9686, 0.9809] FPR 0.0103; R4 F1 0.9767 [0.9708, 0.9827] FPR 0.0067. R5 official F1 is not outside R4's CI; R5 official FPR is not clearly higher (CIs overlap). gold_test_r2 (n=132) R5 F1 0.9863 [0.9677, 1.000]. ood_hard (n=532) FPR was 0.493 under R3 and is 0.116 [0.076, 0.161] under R5 (F1 0.936 [0.915, 0.955]). soc_agentic (n=180, held-out) R5 F1 0.9459, has_triage 0.989, task accuracy 0.767, vs R4 0.943 / 0.000 / 0.000. general_standard: R3 79/90, R4 77/90, R5 76/90; probe 23/25 throughout (base 24/25 on the probe, 82/90 on the 90-item check).

## How to reproduce

Training (1× H100, Halo 1.3.0, published dataset `duke01/teger-phishing-r3`):

```bash
# R3 (historical): modal run teger-ft/train_modal.py --phase r3
# R5 (submitted): warm-start from R4 ckpt-144
modal run teger-ft/train_r5_modal.py
```

R3 used `teger-ft/configs/sft-qwen3-4b-lora-r3.yaml` (2 epochs, lr 1e-4, ckpt-258). R4 and R5 are new warm-start runs with a fresh 1-epoch cosine (lr 5e-5, warmup 16), not literal Halo `resume_from_checkpoint`. Published adapter on `main`: `duke01/teger-qwen3-4b-phishing-lora` (R5 ckpt-159). Tags `r3` and `r4` keep the earlier checkpoints.

Judges should re-score from a clean checkout of this branch on the official Halo 1.3.0 image, using only public Hub artifacts (the `teger-ft/` package is an addition and is not present at the official `base_commit`):

```bash
# run.command — 30-minute smoke
python teger-ft/eval/run_judge_eval.py \
  --model duke01/teger-qwen3-4b-phishing-lora \
  --dataset duke01/teger-phishing-r3 --split test \
  --max-samples 32 --output-dir /tmp/teger-smoke

# finetune.eval_command — full original test (swap --model for the base)
python teger-ft/eval/run_judge_eval.py \
  --model duke01/teger-qwen3-4b-phishing-lora \
  --dataset duke01/teger-phishing-r3 --split test \
  --output-dir /tmp/teger-eval
```

Other splits: `--split gold_test_r2`, `--split general`, `--split general_standard`, `--split ood_spamassassin`, `--split ood_hard`, `--split soc_agentic`. Official test/gold use the original system prompt; `ood_hard` uses the extended prompt; `soc_agentic` uses the SOC prompt. Decoding is greedy; `--seed` is accepted for a 3-seed interface but does not change greedy outputs. A prior public-artifact rerun of the R3 adapter produced three identical n=32 smokes and original-test F1 0.9749 versus the then volume-eval 0.9753. The R5 official-test numbers above come from the same `run_judge_eval.py` path against the volume checkpoint whose `adapter_model.safetensors` SHA-256 is `39f427143ccccc0667c1d12b54c002a065e40fc943ccaef79ec7f15998208c7c` (uploaded as `main`).

## What it builds on

Qwen3-4B-Instruct-2507; Halo / whitehalo 1.3.0; ealvaradob/phishing-dataset; darkknight25/phishing_benign_email_dataset; databricks/databricks-dolly-15k (CC-BY-SA-3.0, 400-row slice). Same entries as `builds_on` in `submission.yaml`.

## Limits

Weak labels on the large corpora are imperfect; some near-duplicate templates have conflicting binary labels. Exact and template-key train/test copies are zero, but 259/3,243 original-test items have char 3–5gram cosine ≥ 0.95 vs train (shared ealvaradob templates). Clean-subset F1 is 0.974 [0.967, 0.980], ranking unchanged. gold_test_r2 has no text overlap with train (max cosine 0.59) but is same-author gpt-4.1-mini gold, not an independent real-world set; benign FPR is 2/24 with a wide CI. R3 vs R1 original-test F1 CIs overlap; R3 vs zero-shot does not. gold F1 vs zero-shot CIs overlap; tactic micro-F1 does not. Agent-threat support on the original test is only 9 items. The 25-item general probe has the base model one point ahead (24/25 vs 23/25). On a 90-item GSM8K+ARC-Easy check, R3 scores 79/90 vs 82/90 for the base (a modest 3-item drop). Eval is a single greedy pass (3 greedy seeds would match); we report bootstrap CIs instead of sampling. The public dataset omits 10 licence-unverified rows that were in training, so a public retrain is not byte-identical. A 400-item SpamAssassin OOD sample (vintage ham/spam, near-dups dropped) scores R3 F1 0.970 [0.952, 0.986], tying TF-IDF and beating zero-shot 0.899 [0.867, 0.928]; it is an easy lexical-shift test, not modern phishing. A later eval-only `ood_hard` set (n=532) covers modern, African-context, non-English, and log-channel items: R3 F1 0.840 [0.809, 0.868] but benign FPR 0.493. R4/R5 cut that FPR to 0.133 / 0.116. general_standard drifted 79 → 77 → 76 / 90. Official R5 FPR is slightly higher than R4 at the point estimate; CIs overlap. On `soc_agentic`, R5 door predictions lean `two_way`, and exact verdict match is weak because gold verdicts are free-form. No calibration. Not a mail gateway. Do not use it to write phishing or exploits.

The public writeup is a no-sign-in Hugging Face Space: https://huggingface.co/spaces/duke01/teger-halo-writeup (also set as `writeup` in `submission.yaml`). This commit keeps `final_review: false` because the required X post URL is not live yet (draft only, not posted). After that URL exists, set `finetune.post` and `final_review: true` in a later commit before the cutoff.

## Harder held-out test (`ood_hard`, n=532, eval-only)

Modern 2023–2026, African-context, non-English, and autonomous-agent intrusion / log slices (items may belong to more than one slice). Never used for training. Generator for new synthetics: Llama 3.3 70B via OpenRouter (not the training-gold model). Verified by gpt-4.1 and hand-reviewed. Near-dup vs R3 train, char cosine ≥ 0.9: 0 dropped. 50 AfriScam Kenya synthetics (CC-BY-4.0) are included with attribution; several other public corpora were skipped for licence or access reasons.

Bootstrap 95% CIs (2,000 resamples, seed 42), greedy, extended inference prompt:

| Model | Phish F1 | Benign FPR | Tactic micro-F1 | JSON valid |
|---|---|---|---|---|
| **R3 LoRA (ckpt-258)** | **0.840 [0.809, 0.868]** | 0.493 [0.426, 0.561] | 0.321 [0.281, 0.362] | 0.996 [0.991, 1.000] |
| R1 LoRA (ckpt-306) | 0.809 [0.774, 0.839] | 0.449 [0.384, 0.514] | 0.308 [0.270, 0.344] | 1.000 |
| Zero-shot Qwen3-4B | 0.774 [0.737, 0.807] | 0.507 [0.442, 0.573] | 0.376 [0.345, 0.407] | 0.966 [0.951, 0.979] |
| TF-IDF + logreg | 0.736 [0.700, 0.769] | 0.773 [0.719, 0.826] | — | n/a |

Under R3 the serious weakness was benign FPR (49% overall; 55% African; 57% non-English). **R4 and R5 were run.** R4 cut ood_hard FPR to 0.133 [0.088, 0.181] (F1 0.930). R5 holds that gain (FPR 0.116 [0.076, 0.161], F1 0.936) and adds held-out SOC skills (task accuracy 0.767, has_triage 0.989, tactic micro-F1 0.612 vs R4 0.275). The submitted adapter is R5; tags `r3` and `r4` remain.

## Acknowledgment

- Rules read and accepted by: @dukemawex, 2026-12-02
