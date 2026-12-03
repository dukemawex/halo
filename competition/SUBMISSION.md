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

The model reads one piece of text and returns a JSON verdict.

- **Input:** a message or record as text, prefixed with a channel line (`Channel: email | sms | chat | web | url | tool | voice | log | alert | inventory | usage_log`): emails, SMS and chat messages, URLs, web or tool output, request/agent log excerpts, and SOC alerts, asset-inventory records, and AI/remote-access usage logs.
- **Output:** a single JSON object with `label` (`phish` or `benign`), `tactics` (slugs from a fixed 17-slug taxonomy plus five SOC slugs, `none` for benign), and a short `explanation` quoting the cue. There is no confidence score field. Under the SOC system prompt the object also carries `task` and a `triage` block: `verdict` (`malicious`, `false_positive`, `insufficient_evidence`, `sanctioned`, `needs_review`), `severity`, `evidence` (list), `recommended_next_step`, `door` (`two_way` or `one_way`), and `needs_human_approval`. Official Halo judging uses only `{label, tactics, explanation}`.
- **Languages:** mostly English. Training and test sets also include French, Spanish, Portuguese, Arabic, Swahili, Igbo, Yoruba, Hausa, and Nigerian Pidgin items; non-English accuracy is lower (ood_hard non-English F1 0.850, benign FPR 0.100).
- **Intended use:** classifying inbound messages and logs for phishing, social engineering, prompt injection against AI agents, and SOC triage, as a first-pass signal before human review or a mail gateway verdict.

We added a Halo 1.3.0 LoRA SFT run (official Qwen3-4B recipe) that post-trains Qwen3-4B-Instruct-2507 as Teger, an explainable phishing and social-engineering detector. The model returns compact JSON with a phish/benign label, tactics from a fixed taxonomy (including agent-targeted threats and optional SOC slugs), and a short evidence-based explanation. Official judging still uses the original system prompt and the {label, tactics, explanation} contract.

Round 3 recovered official-test and hard-gold F1 but false-alarmed on official-looking African and non-English benign alerts (ood_hard FPR 49%). Round 4, warm-started from R3 ckpt-258, cut that FPR to 13% with official F1 still inside R3's CI. Round 5, warm-started from R4 ckpt-144, added six SOC-analysis skills (ckpt-159). Round 6, warm-started from R5 ckpt-159 with a lighter schedule, added general-replay and non-English/official benign gold plus a real-world held-out test, and is the submitted default (ckpt-80). Official F1 stays within R5's CI; official FPR is <= R5; general holds 76/90; non-English FPR improved. Tags r3, r4, and r5 stay on the model repo.

## Result

Headline: binary phish F1 on the frozen original held-out test (n=3,243), 1× H100, greedy decoding, max_new_tokens=768, one run (repeats=1, seed 42 for the dataset build). Untuned base model 0.8563 F1, 95% bootstrap CI [0.843, 0.870]; submitted R6 adapter 0.9769 F1 [0.9707, 0.9826], benign FPR 0.0108 [0.0063, 0.0156], tactic-set micro-F1 0.701, JSON valid rate 1.0. Same-protocol comparison: R5 F1 0.9785 [0.9724, 0.9838] FPR 0.0114; R4 F1 0.9767 [0.9708, 0.9827] FPR 0.0067; R3 F1 0.9749 [0.9686, 0.9809] FPR 0.0103. R6 official F1 stays within R5's CI; official FPR is <= R5. gold_test_r2 (n=132, 24 benign, wide FPR CIs) R6 F1 0.9862 [0.9674, 1.000] FPR 0.083. ood_hard (n=532) FPR is 0.071 [0.040, 0.109] under R6 vs 0.116 under R5 and 0.493 under R3; non-English FPR 0.100 vs R5 0.171. soc_agentic (n=180) R6 F1 0.9364, has_triage 0.972, task accuracy 0.728, tactic micro-F1 0.633; R3 now scored (F1 0.940, no triage). general_standard: R3 79/90, R4 77/90, R5 76/90, R6 76/90 (ideal ≥79 not recovered); probe 23/25 throughout. Real-world held-out test (n=180, 6 Scamwatch quotes + 174 Nazario CC-BY-4.0 emails, phishing-only): R6 F1 0.9318, R5 0.9595.


Open public benchmarks (R6 vs zero-shot Qwen3-4B, greedy, seed 42, bootstrap 95% CIs, 2,000 resamples; near-dups at char cosine ≥ 0.9 vs all train dropped first; no benchmark item text is in this repo). Detection: UCI SMS Spam (n=326 after dropping 812/1747, Hub license unknown / UCI research corpus) F1 0.963 [0.941, 0.982] vs base 0.881; Deysi/spam-detection-dataset test (n=1000, Apache-2.0, general spam) F1 0.982 [0.973, 0.990] vs 0.872; zefang-liu/phishing-email-dataset (n=498 after dropping 1467/2000, LGPL-3.0) F1 0.971 [0.955, 0.986] vs 0.890. R6 FPR is lower on all three. Security-knowledge retention (eval only; CC-BY-NC-SA-4.0 sets not redistributed): CyberMetric-2000 (Apache-2.0, n=500) 0.874 vs 0.872; CTIBench MCQ (CC-BY-NC-SA-4.0, n=500) 0.652 vs 0.626; SecQA v1+v2 test (CC-BY-NC-SA-4.0, n=210) 0.976 vs 0.981. All paired Δ CIs include 0. Tables: model card and writeup Space.

## How to reproduce

Training (1× H100, Halo 1.3.0, published dataset `duke01/teger-phishing-r3`):

```bash
# R3 (historical): modal run teger-ft/train_modal.py --phase r3
# R6 (submitted): warm-start from R5 ckpt-159
modal run teger-ft/train_r6_modal.py
```

R3 used `teger-ft/configs/sft-qwen3-4b-lora-r3.yaml` (2 epochs, lr 1e-4, ckpt-258). R4, R5, and R6 are new warm-start runs with a fresh cosine (not literal Halo `resume_from_checkpoint`). R6 used lr 3e-5, warmup 8, 80 steps. Published adapter on `main`: `duke01/teger-qwen3-4b-phishing-lora` (R6 ckpt-80). Tags `r3`, `r4`, and `r5` keep the earlier checkpoints.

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

Other splits: `--split gold_test_r2`, `--split general`, `--split general_standard`, `--split ood_spamassassin`, `--split ood_hard`, `--split soc_agentic`. Official test/gold use the original system prompt; `ood_hard` uses the extended prompt; `soc_agentic` uses the SOC prompt. Decoding is greedy; `--seed` is accepted for a 3-seed interface but does not change greedy outputs. A prior public-artifact rerun of the R3 adapter produced three identical n=32 smokes and original-test F1 0.9749 versus the then volume-eval 0.9753. The R6 official-test numbers above come from the same `run_judge_eval.py` path against the volume checkpoint whose `adapter_model.safetensors` SHA-256 is `bf8279f09ec05c41841d04f0ab46781abcaa29c1e2e08560c52045d16a1395c9` (uploaded as `main`, tag `r6`).

## What it builds on

Qwen3-4B-Instruct-2507; Halo / whitehalo 1.3.0; ealvaradob/phishing-dataset; darkknight25/phishing_benign_email_dataset; databricks/databricks-dolly-15k (CC-BY-SA-3.0); openai/gsm8k (MIT) and allenai/ai2_arc ARC-Easy (CC-BY-SA-4.0) in the R6 general-replay slice. Same entries as `builds_on` in `submission.yaml`. The R6 training mix is `train_r6_sft.jsonl` on duke01/teger-phishing-r3 (11,005 public rows of 11,009; four licence-unverified advisory IDs omitted), built by `teger-ft/scripts/build_dataset_r6.py`.

## Limits

Weak labels on the large corpora are imperfect; some near-duplicate templates have conflicting binary labels. Exact and template-key train/test copies are zero, but 259/3,243 original-test items have char 3–5gram cosine ≥ 0.95 vs train (shared ealvaradob templates). Clean-subset F1 is 0.974 [0.967, 0.980], ranking unchanged. gold_test_r2 has no text overlap with train (max cosine 0.59) but is same-author gpt-4.1-mini gold, not an independent real-world set; benign FPR is 2/24 with a wide CI. R3 vs R1 original-test F1 CIs overlap; R3 vs zero-shot does not. gold F1 vs zero-shot CIs overlap; tactic micro-F1 does not. Agent-threat support on the original test is only 9 items. The 25-item general probe has the base model one point ahead (24/25 vs 23/25). On a 90-item GSM8K+ARC-Easy check, R3 scores 79/90 vs 82/90 for the base (a modest 3-item drop). Eval is a single greedy pass (3 greedy seeds would match); we report bootstrap CIs instead of sampling. The public R3 train_sft omits 10 licence-unverified rows that were in R3 training, and the public R6 mix omits four of those that landed in the R6 replay, so a public retrain is not byte-identical. A 400-item SpamAssassin OOD sample (vintage ham/spam, near-dups dropped) scores R3 F1 0.970 [0.952, 0.986], tying TF-IDF and beating zero-shot 0.899 [0.867, 0.928]; it is an easy lexical-shift test, not modern phishing. A later eval-only `ood_hard` set (n=532) covers modern, African-context, non-English, and log-channel items: R3 F1 0.840 [0.809, 0.868] but benign FPR 0.493. R4/R5 cut that FPR to 0.133 / 0.116. general_standard drifted 79 → 77 → 76 / 90. Official R5 FPR is slightly higher than R4 at the point estimate; CIs overlap. On `soc_agentic`, R5 door predictions lean `two_way`, and exact verdict match is weak because gold verdicts are free-form. No calibration. Not a mail gateway. Do not use it to write phishing or exploits.

The public writeup is a no-sign-in Hugging Face Space: https://huggingface.co/spaces/duke01/teger-halo-writeup (also set as `writeup` in `submission.yaml`).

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
