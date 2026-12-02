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

Headline: binary phish F1 on the frozen original held-out test (n=3,243), 1× H100, greedy decoding, max_new_tokens=768, one run (repeats=1, seed 42 for the dataset build). Untuned base model 0.8563 F1, 95% bootstrap CI [0.843, 0.870]; this adapter 0.9753 F1 [0.969, 0.981]. Benign FPR 0.1662 [0.149, 0.183] → 0.0103 [0.006, 0.015]; tactic-set micro-F1 0.1331 [0.121, 0.146] → 0.6989 [0.667, 0.731]; JSON valid rate 0.9963 → 1.0. On gold_test_r2 (n=132) F1 0.9577 [0.925, 0.982] → 0.9767 [0.954, 0.995] (F1 CIs overlap; tactic micro-F1 0.377 [0.332, 0.422] → 0.789 [0.740, 0.836] does not). On a 25-item general probe, accuracy 0.96 → 0.92 (23/25). After dropping 259 original-test items with char cosine ≥ 0.95 vs train, R3 F1 is 0.9738 [0.967, 0.980] (n=2,984); the ranking is unchanged.

## How to reproduce

Training (1× H100, Halo 1.3.0, published dataset `duke01/teger-phishing-r3`):

```bash
modal run teger-ft/train_modal.py --phase r3
```

The R3 training run took about 21 minutes after model load (1,241 s). Config: `teger-ft/configs/sft-qwen3-4b-lora-r3.yaml`. Published adapter: `duke01/teger-qwen3-4b-phishing-lora`.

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

Other splits: `--split gold_test_r2`, `--split general`, `--split general_standard`, `--split ood_spamassassin`. Decoding is greedy; `--seed` is accepted for a 3-seed interface but does not change greedy outputs. A public-artifact rerun on 1× H100 (Halo 1.3.0) produced three identical n=32 smokes and original-test F1 0.9749 versus the volume-eval 0.9753 (Δ=0.0004, inside the CI). gold_test_r2 F1 matched at 0.9767.

## What it builds on

Qwen3-4B-Instruct-2507; Halo / whitehalo 1.3.0; ealvaradob/phishing-dataset; darkknight25/phishing_benign_email_dataset; databricks/databricks-dolly-15k (CC-BY-SA-3.0, 400-row slice). Same entries as `builds_on` in `submission.yaml`.

## Limits

Weak labels on the large corpora are imperfect; some near-duplicate templates have conflicting binary labels. Exact and template-key train/test copies are zero, but 259/3,243 original-test items have char 3–5gram cosine ≥ 0.95 vs train (shared ealvaradob templates). Clean-subset F1 is 0.974 [0.967, 0.980], ranking unchanged. gold_test_r2 has no text overlap with train (max cosine 0.59) but is same-author gpt-4.1-mini gold, not an independent real-world set; benign FPR is 2/24 with a wide CI. R3 vs R1 original-test F1 CIs overlap; R3 vs zero-shot does not. gold F1 vs zero-shot CIs overlap; tactic micro-F1 does not. Agent-threat support on the original test is only 9 items. The 25-item general probe has the base model one point ahead (24/25 vs 23/25). On a 90-item GSM8K+ARC-Easy check, R3 scores 79/90 vs 82/90 for the base (a modest 3-item drop). Eval is a single greedy pass (3 greedy seeds would match); we report bootstrap CIs instead of sampling. The public dataset omits 10 licence-unverified rows that were in training, so a public retrain is not byte-identical. A 400-item SpamAssassin OOD sample (vintage ham/spam, near-dups dropped) scores R3 F1 0.970 [0.952, 0.986], tying TF-IDF and beating zero-shot 0.899 [0.867, 0.928]; it is an easy lexical-shift test, not modern phishing. A later eval-only `ood_hard` set (n=532) covers modern, African-context, non-English, and log-channel items: R3 F1 0.840 [0.809, 0.868] but benign FPR 0.493. No calibration. Not a mail gateway. Do not use it to write phishing or exploits.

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

R3 is strongest on the modern slice (F1 0.849) and on agent-intrusion logs (F1 0.885 vs zero-shot 0.373). African and non-English F1 CIs overlap zero-shot. The serious weakness is benign FPR (49% overall; 55% African; 57% non-English). We did not retrain. A small round 4 focused on official African/non-English benign alerts and the log channel is recommended only if the team lead approves (estimate $10–20, 4–8 hours, before 10 Dec 2026 23:59 Africa/Lagos).

## Acknowledgment

- Rules read and accepted by: @dukemawex, 2026-12-02
