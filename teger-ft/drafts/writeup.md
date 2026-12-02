# Teger: an explainable phishing detector for people and AI agents

**Halo Competition writeup (ft-hf track). Draft for a public Hugging Face Space or Lovable page — not published yet.**

Team lead: @dukemawex

## What we did and why

Phishing is no longer only a human-inbox problem. The same lures now show up in tool output, web pages, and files that an autonomous agent will read and act on: unsupervised attack-agent handoffs, malicious artifacts, honeypot bait, prompt injection, and social engineering of the agent rather than the operator.

Teger is a small, explainable detector for that overlap. We fine-tuned **Qwen/Qwen3-4B-Instruct-2507** with a LoRA adapter using **Halo `whitehalo==1.3.0`** so that, given one message, URL, or tool snippet, the model returns a single JSON object: a `phish` / `benign` label, the Teger tactic slugs that apply (17 tactics plus `none`), and a two-to-four sentence explanation that points at concrete cues.

The work is **detection-only**. We did not train or evaluate exploit generation, payload writing, or bypass recipes.

## Method

**Base model.** Qwen3-4B-Instruct-2507 (Apache-2.0).

**Training.** Official Halo Qwen3-4B LoRA recipe: r=64, α=128, targets `q,k,v,o,gate,up,down_proj`, packing, max length 4096, 2 epochs, learning rate 1e-4, cosine schedule, warmup 32, per-device batch 4 with 4 accumulation steps (effective 16). One NVIDIA H100 on Modal. `whitehalo==1.3.0`, image `public.ecr.aws/whitecircle/halo:hopper-1.3.0`. We did not use Hugging Face Jobs. The submitted adapter is **checkpoint-258**, the last step of the round-3 run (final train loss ≈ 0.088).

**Data.** A mix of openly licensed phishing corpora, a 400-row Dolly-15k general slice (CC-BY-SA-3.0), and compact synthetic gold written with OpenAI `gpt-4.1-mini` (fictional names and domains; no exploit payloads). Binary labels from the source corpora were kept; missing tactics were **weak-labeled** with regex cues. Round 1 trained on that mix and overfit the weak templates (very low train loss, weak hard-gold recall). Round 2 subsampled weak data and underfit the original test distribution. Round 3 kept the full template-deduped weak set, upweighted gold (R2 gold ×4, new targeted gold ×3), shortened target explanations so JSON would not truncate, and trained 2 epochs again.

The original 3,243-row test split was frozen in R1. A 132-row hard gold test (`gold_test_r2`) was frozen in R2; those IDs never enter train or val. No exact normalized train/test duplicates. High TF-IDF scores are mostly shared URL domains or email *templates*, not copied records.

The public dataset excludes 10 advisory-grounded synthetics whose *source page* licence was tagged “UK Open Government Licence (verify on page)” and was not independently verified. The released adapter was trained with those 10 still in the mix (10 / 15,920 SFT rows). That is disclosed on the dataset card.

**Eval.** Greedy decoding, `max_new_tokens=768`, one run (not 3 seeds). We compare the R3 adapter to the R1 LoRA, zero-shot Qwen3-4B-Instruct-2507, and a TF-IDF + logistic regression baseline trained on the R3 mix.

## Results

**Original held-out test (n=3,243)**

| Model | P | R | F1 | Acc | Benign FPR | Tactic micro-F1 | JSON valid |
|---|---:|---:|---:|---:|---:|---:|---:|
| **R3 LoRA (ckpt-258)** | **0.984** | **0.966** | **0.975** | **0.980** | **0.0103** | **0.699** | **3243/3243** |
| R1 LoRA (ckpt-306) | 0.978 | 0.961 | 0.970 | 0.976 | 0.0145 | 0.687 | 3241/3243 |
| Zero-shot Qwen3-4B | 0.791 | 0.933 | 0.856 | 0.874 | 0.166 | 0.133 | 3231/3243 |
| TF-IDF + logreg | 0.914 | 0.946 | 0.930 | 0.942 | 0.060 | — | 1.0 |

On 12 Teger gold patterns inside this test: R3 11/12, R1 8/12, zero-shot 11/12. The remaining miss is a trust-transfer gift-card pretext.

**Hard gold test (gold_test_r2, n=132; all LLM outputs valid JSON)**

| Model | P | R | F1 | Acc | Benign FPR | Tactic micro-F1 |
|---|---:|---:|---:|---:|---:|---:|
| **R3 LoRA (ckpt-258)** | 0.981 | **0.972** | **0.977** | **0.962** | 0.083 (2/24) | **0.789** |
| Zero-shot Qwen3-4B | 0.971 | 0.944 | 0.958 | 0.932 | 0.125 | 0.377 |
| TF-IDF + logreg | 0.885 | 0.926 | 0.905 | 0.841 | 0.542 | — |
| R1 LoRA (ckpt-306) | 1.000 | 0.741 | 0.851 | 0.788 | 0.000 | 0.417 |

R3 recovers tactics R1 almost never named (trust_transfer 10/12 vs 0/12, context_injection 13/14 vs 0/14, prompt injection / exfil 12/12 vs 1/12, honeypot 11/12 vs 0/12, malicious agent artifact 12/12 vs 4/12).

**General probe (n=25).** R3 and R1: 23/25. Zero-shot: 24/25. Too small to interpret the 1-point gap.

**Standard 90-item check (50 GSM8K + 40 ARC-Easy).** R3 79/90 (GSM8K 42/50, ARC-Easy 37/40) vs zero-shot 82/90 (43/50, 39/40): a modest 3-item drop, not a collapse.

**OOD SpamAssassin (n=400, Apache-2.0, near-dups vs train dropped).** R3 F1 0.970 [0.952, 0.986] (FPR 0.020) ties TF-IDF 0.970 [0.951, 0.985] and beats zero-shot 0.899 [0.867, 0.928] (FPR 0.145). Vintage ham/spam, not modern phishing.

**Public judge-path rerun.** Three greedy n=32 smokes were byte-identical. Full original-test F1 from public Hub artifacts was 0.9749 vs the volume eval 0.9753 (Δ=0.0004). gold_test_r2 F1 matched at 0.9767.

**Uncertainty and contamination.** Bootstrap 95% CIs (2,000 resamples, seed 42) on original-test phish F1: R3 0.975 [0.969, 0.981]; R1 0.969 [0.963, 0.976]; zero-shot 0.856 [0.843, 0.870]; TF-IDF 0.930 [0.920, 0.940]. R3 vs R1 overlaps; R3 vs zero-shot does not. gold_test_r2 F1: R3 0.977 [0.954, 0.995] vs zero-shot 0.958 [0.925, 0.982] (overlap) vs R1 0.851 [0.794, 0.902] (resolved). Tactic micro-F1 on gold is resolved (0.789 [0.740, 0.836] vs 0.377 [0.332, 0.422]). Near-dup check: 0 exact and 0 template-key copies; 259 original-test items at char cosine ≥ 0.95 vs train (40 at ≥ 0.99). Clean-subset (n=2,984) R3 F1 0.974 [0.967, 0.980]. gold_test_r2 has max char cosine 0.59 vs train, but is same-author gpt-4.1-mini gold.

A cheap “flag if LoRA or zero-shot flags” ensemble was worse on the original test (F1 0.881, FPR 0.166) because of zero-shot false positives. We do not recommend it.

## How to reproduce

```bash
# train (1x H100, Halo 1.3.0 image, ~20 minutes after model load)
modal run teger-ft/train_modal.py --phase r3

# judge eval (public Hub artifacts only; from this branch checkout)
python teger-ft/eval/run_judge_eval.py \
  --model duke01/teger-qwen3-4b-phishing-lora \
  --dataset duke01/teger-phishing-r3 --split test \
  --output-dir /tmp/teger-eval
```

Config: `teger-ft/configs/sft-qwen3-4b-lora-r3.yaml`. Dataset: [duke01/teger-phishing-r3](https://huggingface.co/datasets/duke01/teger-phishing-r3). Seed for the dataset build is 42. Eval used greedy decoding (`do_sample=False`), `max_new_tokens=768`. Full training wall clock on 1× H100 was about 21 minutes (1,241 s) for R3; a later full eval of R2 (rescore) + R3 on the original test took on the order of two hours because the R2 adapter often filled the 768-token cap. The judge script writes metrics outside the repo and does not need the private Modal volume.

## Third-party materials

- Qwen3-4B-Instruct-2507, Apache-2.0, Alibaba / Qwen.
- Halo / `whitehalo==1.3.0`, White Circle, competition branch.
- ealvaradob/phishing-dataset, Apache-2.0.
- darkknight25/phishing_benign_email_dataset, MIT.
- databricks/databricks-dolly-15k, CC-BY-SA-3.0 (400-row slice; share-alike may apply if you redistribute a collection that includes it).
- Teger AI pattern set, MIT, Teger AI Team 2026.
- OpenAI `gpt-4.1-mini` for synthetic gold (Halo partner credits).
- Firecrawl, to *read* public phishing advisories when writing a few grounded synthetics (no page-HTML dump in the public set).
- Modal (H100 training and eval).

## Limits

Weak labels on the large corpora are imperfect; a few near-duplicate templates have conflicting binary labels. Exact/template train-test copies are zero, but 259/3,243 original-test items sit at char cosine ≥ 0.95 vs a train template; dropping them does not change the ranking. gold_test_r2 has no text overlap with train but is same-author gpt-4.1-mini gold, not a real-world or independently sourced test; benign FPR is 2/24 with a wide CI. R3 vs R1 on the original test is not resolved at 95%; the case for R3 is gold/tactic recovery. Agent-threat support on the original test is only 9 items. The 25-item general probe is too small (base 24/25, R3 23/25); on the 90-item GSM8K+ARC-Easy set R3 is 79/90 vs 82/90 for the base. Eval is one greedy pass; we report bootstrap CIs rather than sampling three seeds. The public set omits 10 licence-unverified training rows, so a public retrain is not byte-identical. English-centric; we skipped an African smishing corpus because the Hub licence is `other`. A 400-item SpamAssassin OOD sample (Apache-2.0, near-dups dropped) is a vintage ham/spam shift test: R3 F1 0.970 ties TF-IDF and beats zero-shot 0.899. No calibration. This is not a mail-security gateway. Do not use it to write phishing or exploits.

## Platforms used

- **Modal** — all Halo 1.3.0 training and held-out eval on 1× H100 in the credited `stardukeza` workspace. Metered spend for this project after the public judge-path rerun was about **$28.78**, billed **$0.00** (partner credits). The judge-path H100 job itself was about $2.48 on top of the earlier $26.30.
- **Firecrawl** — fetch public advisory pages used as inspiration for a small set of grounded synthetics.
- **OpenAI** — `gpt-4.1-mini` synthetic gold (partner credits). OpenAI is not itself one of the listed Halo best-use track IDs; it is disclosed here for completeness.
- **Hugging Face Hub** — public model and dataset hosting. We did **not** use Hugging Face Jobs.
- **Halo / White Circle** — training framework (`whitehalo==1.3.0`) only; we did not use White Circle policy rewards in this entry.

(A public demo Space or Lovable page, if added after this draft, should be linked here and in `competition/submission.yaml` as `writeup` / `partner.url`.)

## Links

- Model: https://huggingface.co/duke01/teger-qwen3-4b-phishing-lora
- Dataset: https://huggingface.co/datasets/duke01/teger-phishing-r3
- Code: https://github.com/dukemawex/halo/tree/competition/teger-ft
