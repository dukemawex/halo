# Teger: an explainable phishing detector for people and AI agents

**Halo Competition writeup (ft-hf track).** This page is the public writeup. The adapter was **trained with Halo (`whitehalo==1.3.0`)**.

Team lead: @dukemawex

- Model: [duke01/teger-qwen3-4b-phishing-lora](https://huggingface.co/duke01/teger-qwen3-4b-phishing-lora)
- Dataset: [duke01/teger-phishing-r3](https://huggingface.co/datasets/duke01/teger-phishing-r3)
- Code: [dukemawex/halo `competition` / `teger-ft`](https://github.com/dukemawex/halo/tree/competition/teger-ft)
- This writeup: [duke01/teger-halo-writeup](https://huggingface.co/spaces/duke01/teger-halo-writeup)

## What we did and why

Phishing is no longer only a human-inbox problem. The same lures now show up in tool output, web pages, and files that an autonomous agent will read and act on: unsupervised attack-agent handoffs, malicious artifacts, honeypot bait, prompt injection, and social engineering of the agent rather than the operator. In early December 2026, a public report from Aravind Srinivas (Perplexity) described a multi-week autonomous agent campaign that probed cloud metadata, hunted credentials, and rotated disposable accounts — a reminder that detectors also need to read **logs and traces**, not only mail.

Teger is a small, explainable detector for that overlap. We fine-tuned **Qwen/Qwen3-4B-Instruct-2507** with a LoRA adapter using **Halo `whitehalo==1.3.0`** so that, given one message, URL, tool snippet, or (at eval time) a short log/trace, the model returns a single JSON object: a `phish` / `benign` label, the Teger tactic slugs that apply, and a two-to-four sentence explanation that points at concrete cues.

The work is **detection-only**. We did not train or evaluate exploit generation, payload writing, or bypass recipes. Links in eval data are defanged or use `.example` / `.invalid` domains; external IPs in log items use RFC 5737 documentation space. Naming `169.254.169.254` as a metadata indicator is allowed.

## Method

**Base model.** Qwen3-4B-Instruct-2507 (Apache-2.0).

**Training.** Official Halo Qwen3-4B LoRA recipe: r=64, α=128, targets `q,k,v,o,gate,up,down_proj`, packing, max length 4096, 2 epochs, learning rate 1e-4, cosine schedule, warmup 32, per-device batch 4 with 4 accumulation steps (effective 16). One NVIDIA H100 on Modal. `whitehalo==1.3.0`, image `public.ecr.aws/whitecircle/halo:hopper-1.3.0`. We did not use Hugging Face Jobs. The submitted adapter is **checkpoint-258**, the last step of the round-3 run (final train loss ≈ 0.088). Weights were not changed after this writeup or the harder test.

**Data.** A mix of openly licensed phishing corpora, a 400-row Dolly-15k general slice (CC-BY-SA-3.0), and compact synthetic gold written with OpenAI `gpt-4.1-mini` (fictional names and domains; no exploit payloads). Binary labels from the source corpora were kept; missing tactics were **weak-labeled** with regex cues. Round 1 trained on that mix and overfit the weak templates. Round 2 subsampled weak data and underfit the original test distribution. Round 3 kept the full template-deduped weak set, upweighted gold (R2 gold ×4, new targeted gold ×3), shortened target explanations so JSON would not truncate, and trained 2 epochs again.

The original 3,243-row test split was frozen in R1. A 132-row hard gold test (`gold_test_r2`) was frozen in R2; those IDs never enter train or val. A later **eval-only** hard set (`ood_hard`, n=532) was never used for training.

The public dataset excludes 10 advisory-grounded synthetics whose source-page licence was not independently verified. The released adapter was trained with those 10 still in the mix (10 / 15,920 SFT rows). That is disclosed on the dataset card.

**Eval.** Greedy decoding, `max_new_tokens=768`, one run (not 3 seeds). We compare the R3 adapter to the R1 LoRA, zero-shot Qwen3-4B-Instruct-2507, and a TF-IDF + logistic regression baseline trained on the R3 mix. Official Halo test/gold keep the training system prompt. `ood_hard` is scored with an extended prompt that adds a `log` channel and three 2026-12 detection slugs (`ssrf_metadata_probe`, `credential_harvest_recon`, `sybil_account_rotation`), still in the same JSON shape. Those slugs were **not** in R3 training.

## Results

Intervals below are percentile bootstrap 95% CIs from 2,000 resamples of (gold, pred) pairs, seed 42, when a CI is shown.

**Original held-out test (n=3,243)**

| Model | P | R | F1 | Acc | Benign FPR | Tactic micro-F1 | JSON valid |
|---|---:|---:|---:|---:|---:|---:|---:|
| **R3 LoRA (ckpt-258)** | **0.984** | **0.966** | **0.975** [0.969, 0.981] | **0.980** | **0.0103** | **0.699** | **3243/3243** |
| R1 LoRA (ckpt-306) | 0.978 | 0.961 | 0.970 [0.963, 0.976] | 0.976 | 0.0145 | 0.687 | 3241/3243 |
| Zero-shot Qwen3-4B | 0.791 | 0.933 | 0.856 [0.843, 0.870] | 0.874 | 0.166 | 0.133 | 3231/3243 |
| TF-IDF + logreg | 0.914 | 0.946 | 0.930 [0.920, 0.940] | 0.942 | 0.060 | — | n/a |

On 12 Teger gold patterns inside this test: R3 11/12, R1 8/12, zero-shot 11/12. The remaining miss is a trust-transfer gift-card pretext. After dropping 259 near-duplicate test items (char cosine ≥ 0.95 vs train), R3 F1 on n=2,984 is 0.974 [0.967, 0.980].

**Hard gold test (gold_test_r2, n=132; all LLM outputs valid JSON)**

| Model | P | R | F1 | Acc | Benign FPR | Tactic micro-F1 |
|---|---:|---:|---:|---:|---:|---:|
| **R3 LoRA (ckpt-258)** | 0.981 | **0.972** | **0.977** [0.954, 0.995] | **0.962** | 0.083 (2/24) | **0.789** [0.740, 0.836] |
| Zero-shot Qwen3-4B | 0.971 | 0.944 | 0.958 [0.925, 0.982] | 0.932 | 0.125 | 0.377 [0.332, 0.422] |
| TF-IDF + logreg | 0.885 | 0.926 | 0.905 | 0.841 | 0.542 | — |
| R1 LoRA (ckpt-306) | 1.000 | 0.741 | 0.851 [0.794, 0.902] | 0.788 | 0.000 | 0.417 |

Phish F1 vs zero-shot is not resolved at 95% (CIs overlap); tactic micro-F1 is. R3 recovers tactics R1 almost never named (trust_transfer 10/12 vs 0/12, context_injection 13/14 vs 0/14, prompt injection / exfil 12/12 vs 1/12, honeypot 11/12 vs 0/12, malicious agent artifact 12/12 vs 4/12).

**General ability.** Probe n=25: R3 23/25, zero-shot 24/25. Standard 90-item check (50 GSM8K MIT + 40 ARC-Easy CC-BY-SA): R3 79/90 (GSM8K 42/50, ARC-Easy 37/40) vs zero-shot 82/90 (43/50, 39/40) — a modest 3-item drop, not a collapse.

**OOD SpamAssassin (n=400, Apache-2.0, near-dups vs train dropped).** R3 F1 0.970 [0.952, 0.986] (FPR 0.020) ties TF-IDF 0.970 [0.951, 0.985] and beats zero-shot 0.899 [0.867, 0.928] (FPR 0.145). Vintage ham/spam, not modern phishing.

**Public judge-path rerun.** Three greedy n=32 smokes were byte-identical. Full original-test F1 from public Hub artifacts was 0.9749 vs the volume eval 0.9753 (Δ=0.0004). gold_test_r2 F1 matched at 0.9767.

### Harder held-out test (`ood_hard`, n=532, eval-only)

A new split of [duke01/teger-phishing-r3](https://huggingface.co/datasets/duke01/teger-phishing-r3), **never used for training**. Composition after licence review, gpt-4.1 verification, a char-cosine ≥ 0.9 near-dup filter vs all R3 train (0 dropped; max cosine 0.52), and a hand review of every automatic relabel:

| Slice (items may belong to more than one) | n | Phish | Benign |
|---|---:|---:|---:|
| Modern 2023–2026 (QR/quishing, MFA fatigue, OAuth consent, fake invoices/DocuSign, AI-voice transcripts, agent-targeted lures) | 230 | 124 | 106 |
| African context (M-Pesa, MTN MoMo, OPay/PalmPay, BVN/NIN, bank SMS, job/visa, WhatsApp, 419, plus official OTP/transaction alerts) | 260 | 158 | 102 |
| Non-English (French, Swahili, Yoruba, Hausa, Igbo, Nigerian Pidgin, Arabic, Portuguese, Spanish, with benign counterparts) | 155 | 85 | 70 |
| Autonomous-agent intrusion / `log` channel (SSRF-metadata probes, credential recon, sybil/proxy rotation, plus crawler/uptime/CI/VPN/bulk-signup counterparts) | 96 | 47 | 49 |
| **Packed set** | **532** | **307** | **225** |

Languages: English 377, Swahili 33, French 23, Nigerian Pidgin 20, Arabic 14, Portuguese 14, Spanish 13, Hausa 13, Igbo 13, Yoruba 12.

**Sources.** 50 Kenya synthetics from [Afrieval/AfriScam](https://huggingface.co/datasets/Afrieval/AfriScam) (CC-BY-4.0; source `review_status` is still `pending_review`; real-world AfriScam rows were not republished). The rest is new synthetic gold from **meta-llama/llama-3.3-70b-instruct** via OpenRouter — a different generator from the training gold (`gpt-4.1-mini`) — verified by OpenAI **gpt-4.1** and hand-reviewed. We skipped Hub datasets tagged `license: other` or with unclear/gated/OpenRAIL-M licences (details in `ood_hard_SOURCE_NOTES.md` on the dataset repo).

**Overall (bootstrap 95% CIs)**

| Model | Phish F1 | Benign FPR | Tactic micro-F1 | JSON valid |
|---|---|---|---|---|
| **R3 LoRA (ckpt-258)** | **0.840 [0.809, 0.868]** | 0.493 [0.426, 0.561] | 0.321 [0.281, 0.362] | 0.996 [0.991, 1.000] |
| R1 LoRA (ckpt-306) | 0.809 [0.774, 0.839] | **0.449 [0.384, 0.514]** | 0.308 [0.270, 0.344] | **1.000** |
| Zero-shot Qwen3-4B | 0.774 [0.737, 0.807] | 0.507 [0.442, 0.573] | **0.376 [0.345, 0.407]** | 0.966 [0.951, 0.979] |
| TF-IDF + logreg | 0.736 [0.700, 0.769] | 0.773 [0.719, 0.826] | — | n/a |

**By slice, R3 vs baselines (F1 and benign FPR)**

| Slice | R3 F1 | R3 FPR | R1 F1 | Zero-shot F1 | TF-IDF F1 |
|---|---|---|---|---|---|
| Modern | **0.849 [0.798, 0.888]** | 0.377 [0.288, 0.472] | 0.792 [0.733, 0.843] | 0.683 [0.611, 0.744] | 0.701 [0.642, 0.756] |
| African context | 0.846 [0.805, 0.882] | 0.549 [0.455, 0.643] | 0.828 [0.786, 0.867] | 0.833 [0.791, 0.872] | 0.763 [0.714, 0.808] |
| Non-English | 0.804 [0.743, 0.859] | 0.571 [0.455, 0.683] | 0.780 [0.717, 0.835] | 0.794 [0.734, 0.850] | 0.720 [0.647, 0.783] |
| Agent-intrusion logs | **0.885 [0.812, 0.945]** | 0.224 [0.114, 0.343] | 0.720 [0.597, 0.829] | 0.373 [0.211, 0.521] | 0.605 [0.496, 0.701] |

R3 still leads overall F1 and is clearly strongest on the modern slice and on autonomous-agent intrusion logs (zero-shot F1 on that slice is only 0.373). It is **not** clearly ahead of zero-shot on African-context or non-English F1 (CIs overlap). The serious failure mode is **benign false positives**: 49% overall, 55% on the African slice, 57% on non-English. Official-looking bank, OTP, and transaction alerts are over-flagged. Language slices are small; point estimates that should not be over-read include French F1 0.552 with FPR 0.867 (n=23), and Spanish and Igbo FPR 1.0 (n=13 each). Nigerian Pidgin looks healthier (F1 0.941, FPR 0.083, n=20). Tactic micro-F1 on non-English is 0.095 [0.029, 0.172].

On the log slice, R3's higher FPR (0.224) versus R1/zero-shot (0.020) comes with much higher recall: the smaller models are conservative and miss many probes. R3 often names `ssrf_metadata_probe` when the extended prompt is used, but was not trained on that slug or on the `log` channel.

## How to reproduce

```bash
# train (1x H100, Halo 1.3.0 image, ~20 minutes after model load)
modal run teger-ft/train_modal.py --phase r3

# judge eval (public Hub artifacts only; from this branch checkout)
python teger-ft/eval/run_judge_eval.py \
  --model duke01/teger-qwen3-4b-phishing-lora \
  --dataset duke01/teger-phishing-r3 --split test \
  --output-dir /tmp/teger-eval

# harder test (local packed file or the public ood_hard.jsonl)
python teger-ft/eval/run_judge_eval.py \
  --model duke01/teger-qwen3-4b-phishing-lora \
  --dataset duke01/teger-phishing-r3 --split ood_hard \
  --output-dir /tmp/teger-ood-hard
```

Config: `teger-ft/configs/sft-qwen3-4b-lora-r3.yaml`. Dataset build seed is 42. Eval used greedy decoding (`do_sample=False`). Official `run.command` / `eval_command` score the original test and `gold_test_r2` from a clean checkout; they do not train.

## Third-party materials

- Qwen3-4B-Instruct-2507, Apache-2.0, Alibaba / Qwen.
- Halo / `whitehalo==1.3.0`, White Circle, competition branch.
- ealvaradob/phishing-dataset, Apache-2.0.
- darkknight25/phishing_benign_email_dataset, MIT.
- databricks/databricks-dolly-15k, CC-BY-SA-3.0 (400-row slice; share-alike may apply if you redistribute a collection that includes it).
- Teger AI pattern set, MIT, Teger AI Team 2026.
- Afrieval/AfriScam synthetics, CC-BY-4.0 (50 Kenya rows in `ood_hard` only).
- OpenAI `gpt-4.1-mini` for training gold; OpenAI `gpt-4.1` to verify `ood_hard`; OpenRouter `meta-llama/llama-3.3-70b-instruct` to write `ood_hard` synthetics.
- Firecrawl, to read public phishing advisories when writing a few grounded synthetics (no page-HTML dump in the public set).
- Modal (H100 training and eval).

## Limits and a recommended (not run) round 4

Weak labels on the large corpora are imperfect; a few near-duplicate templates have conflicting binary labels. Exact/template train-test copies are zero, but 259/3,243 original-test items sit at char cosine ≥ 0.95 vs a train template; dropping them does not change the ranking. `gold_test_r2` has no text overlap with train but is same-author gpt-4.1-mini gold, not a real-world test; benign FPR is 2/24 with a wide CI. R3 vs R1 on the original test is not resolved at 95%; the case for R3 there is gold/tactic recovery. The 25-item general probe is too small; on the 90-item GSM8K+ARC-Easy set R3 is 79/90 vs 82/90 for the base. Eval is one greedy pass; we report bootstrap CIs rather than sampling three seeds. The public training set omits 10 licence-unverified rows, so a public retrain is not byte-identical.

`ood_hard` is mostly synthetic (a different generator than training gold) plus 50 AfriScam synthetics still marked `pending_review` at source. Log excerpts are short, flattened lines that test indicator recognition, not long-trace hunting. We skipped several African/non-English public datasets because of `license: other`, gating, OpenRAIL-M, or missing labels.

The important new limitation is **high benign FPR on official-looking African and non-English alerts**, and weak tactic naming outside English. R3 is *not* weak on agent-intrusion label F1, but those tactics and the `log` channel were only added at inference time.

We are **not retraining** unless the team lead approves. If approved, a small **round 4** LoRA continuing from checkpoint-258 would add about 300–600 new gold examples: official African and non-English bank/OTP/transaction *benign* counterparts (the main FPR hole), more French/Spanish/Arabic/Igbo pairs, and log-channel items for the three 2026 tactics plus `autonomous_attack_agent`, with the extended prompt used in training. A different generator than both `gpt-4.1-mini` and Llama 3.3 70B should write that gold. We would re-score the original test, `gold_test_r2`, `general_standard`, and `ood_hard` so in-domain FPR and general ability do not regress. Rough incremental cost is **$10–20** (gold and verify about $3–8; 20–40 minutes of H100 training about $2–4; a full eval pass about $3–5) and **4–8 hours** of wall clock, which still fits a 10 December 2026, 23:59 Africa/Lagos deadline if started promptly.

No calibration. This is not a mail-security gateway. Do not use it to write phishing or exploits.

## Platforms and spend

- **Modal** — all Halo 1.3.0 training and held-out eval on 1× H100 in the credited `stardukeza` workspace. After the `ood_hard` eval job, official workspace metered cost was **$30.17**, billed **$0.00** (partner credits). That is about $1.25 above the $28.92 reading after the public judge-path rerun. The `ood_hard` job (`ap-GfY0Ka9hocAXM0pGr19dbJ`) ran about 15 minutes.
- **OpenRouter** — Llama 3.3 70B for `ood_hard` synthetics: **$0.05**.
- **OpenAI** — `gpt-4.1-mini` training gold (partner credits) and `gpt-4.1` verification of `ood_hard` (about **$0.76** at listed $2/$8 per 1M tokens).
- **Firecrawl** — fetch public advisory pages used as inspiration for a small set of grounded synthetics.
- **Hugging Face Hub** — public model, dataset, and this writeup Space. We did **not** use Hugging Face Jobs.
- **Halo / White Circle** — training framework (`whitehalo==1.3.0`) only; we did not use White Circle policy rewards in this entry.

Soft budget was about $50 Modal; we are still under on Modal metered spend. API spend is in addition.

`final_review` in the competition submission stays **false** until a public X post URL is added. This Space is the writeup URL.

## Links

- Model: https://huggingface.co/duke01/teger-qwen3-4b-phishing-lora
- Dataset: https://huggingface.co/datasets/duke01/teger-phishing-r3
- Writeup (this Space): https://huggingface.co/spaces/duke01/teger-halo-writeup
- Code: https://github.com/dukemawex/halo/tree/competition/teger-ft
