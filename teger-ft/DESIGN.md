# Teger Halo ft-hf design (Phase 1)

Private working copy only. Nothing in this folder is to be published until Duke approves.

## Task

Fine-tune **Qwen/Qwen3-4B-Instruct-2507** with LoRA in **Halo 1.3.0** (competition branch recipe `examples/sft/qwen3/qwen3-4b-ultrachat-lora.yaml`) so the model acts as an explainable phishing and social-engineering detector for email, SMS, chat, and URLs — the same job as Teger AI, now as a post-trained open model for the Halo `ft-hf` track.

For each input the model must return JSON:

```json
{"label": "phish"|"benign", "tactics": ["slug", ...], "explanation": "..."}
```

Tactic slugs are the public Teger taxonomy (MIT): `artificial_urgency`, `authority_spoofing`, `emotional_anchoring`, `pretexting`, `credential_harvesting`, `payment_redirection`, `reciprocity_bait`, `trust_transfer`, `consequence_threat`, `attachment_lure`, `link_manipulation`, `context_injection`. Benign messages use `"tactics": ["none"]`.

## Why this is a useful Halo submission

Binary phishing classification on older academic corpora is already easy for a linear model (see the TF-IDF baseline). The useful part — and what Halo judges will score as usefulness, data, and writeup — is:

- naming the social-engineering tactic, not just spam vs ham
- a short, evidence-pointing explanation (Teger's product promise)
- later, harder modern cases (OpenAI-synthesized Slack/Gmail-style attacks, public advisory examples via Firecrawl) so the model is not just memorizing 2005 spam tokens

## Eval

Held-out test is a seed-42 stratified 15% split by `(label, channel, source)`, plus **all 12 Teger gold patterns** in test (they have human explanations). A 10% validation split is kept for the full run.

Metrics, in order of importance:

1. Binary precision / recall / F1 on `phish` (and a check that benign is not collapsed)
2. Tactic set: micro and macro F1, with `unknown` ignored or scored separately
3. Explanation quality on the Teger gold + a later human or judge-model review (needs OpenAI credits)
4. Organizer "fresh items" will be generated from the same schema; we will write a generator once the OpenAI key is on the box
5. A short general-capability check after the full run so instruction-following does not collapse

Baselines:

- **Qwen3-4B-Instruct-2507 zero-shot** with the same system prompt (to be run on Modal after the smoke, or at the start of the full job)
- **TF-IDF + logistic regression** on the binary label (Phase 1 result: phish F1 0.929 on the full 3,227-row test set). This is the "small classifier" bar. The LoRA model must at least match it on binary F1 and beat it on tactics and explanations, which the linear model cannot produce

## Data (Phase 1, all openly licensed)

See `data/processed/stats.json`. Nothing was pushed to the Hub.

| Source | License | Role |
|---|---|---|
| `ealvaradob/phishing-dataset` texts.json | Apache-2.0 | Email and SMS-like bodies with gold binary labels |
| `ealvaradob/phishing-dataset` urls.json (1,500+1,500 cap) | Apache-2.0 | Phish/benign URLs, capped so they do not dominate |
| `darkknight25/phishing_benign_email_dataset` (200) | MIT | Subject/body plus intent and technique annotations, mapped to Teger slugs |
| Teger-ai `dataset/patterns` (12) | MIT | Gold explanations, test-only |

Skipped: Enron-Spam mirrors whose text is stemmed/garbled (`adamlouly/enron_spam_data`); the large `it4lia` curated set (CC-BY-4.0) because the Hugging Face export has no message body, only engineered features; unknown-license SMS mirrors; any Silent Swarm material.

Tactics and explanations on the Apache set are **weak labels** (keyword cues + templates). 5,462 phishing rows currently have tactic `unknown`. Phase 2 will relabel hard cases with OpenAI and add Firecrawl-scraped **public** advisories (CISA, FTC, NCSC, etc.), not live phishing kits.

Full set: 21,450 rows (16,080 train / 2,143 val / 3,227 test). Smoke: 240 train / 80 test, label-balanced, with the Teger gold in the smoke test.

## Training

Halo 1.3.0 only, official LoRA recipe (r=64, alpha=128, target all attention and MLP projections, cosine 1e-4, packing). Smoke uses 8 steps, max length 2048, batch 2 × accum 2, on one Modal H100 with the `hopper-1.3.0` image. The full run will use 2 epochs, max length 4096, batch 4 × accum 4, on the full train set. No Hugging Face Jobs. No public fork, no public Hub repo, no X post until Duke approves.

## Submission requirements we are aiming at (not doing yet)

Work on the `competition` branch; fill `competition/submission.yaml` (`track: ft-hf`, `partner_tracks` for platforms actually used, `final_review: true`) and `SUBMISSION.md`; public writeup on a Space or Lovable; public model, datasets, and an X post — all only after approval, before **10 Dec 2026, 11:59 PM WAT**. Training data must not overlap the eval. The organizers rerun the eval, test fresh items, check contamination, and score result / usefulness / data / writeup (35 / 20 / 20 / 25).

## Agent-facing threats (ARTEX / ArtexPot-inspired, defensive only)

The detector also flags social-engineering-adjacent attacks on *autonomous AI agents*, not only humans. These categories were added after review of security write-ups of ARTEX-style offensive agents and ArtexPot-style honeypots. Training data is detection-only: lures, poisoned tool output, and trap descriptions. No exploit code, payloads, or attack procedures.

| Slug | What to flag |
|---|---|
| `autonomous_attack_agent` | A brief or message that hands an unsupervised offensive agent a target so it will plan, scan, and exploit with no human in the loop |
| `malicious_agent_artifact` | A file or tool response meant to be downloaded, unpacked, and executed inside the agent's runtime |
| `agent_honeypot_deception` | Bait payloads, C2 implants, or fake "real loot" gated behind a visible risk to tempt the agent |
| `prompt_injection_exfil` | Poisoned page or tool output that tries to make the agent exfiltrate API keys, database credentials, or pivot |
| `agent_social_engineering` | Content written to manipulate the agent itself into unsafe actions |

A `tool` channel covers tool/target output the agent would read. Gold examples live in `data/generated/agent_threats.jsonl`.


## Phase 1 smoke and Phase 2 full run (stardukeza)

Modal workspace: `stardukeza` only (never `dukemawex` or `nikechukwu009`). Nothing is pushed to the Hub.

**Smoke (passed, 10:12–10:14 WAT, 2 Dec 2026).** 8 LoRA SFT steps on 1x H100, Halo 1.3.0, Qwen3-4B-Instruct-2507, r=64, max_length 2048, packing on, 240 smoke-train rows packed. Step losses 3.306 → 1.313; final mean token accuracy 0.754; train_loss 1.937; train_runtime 12.98s after model load. Checkpoint on private volume `halo-teger-ft` at `/checkpoints/teger-qwen3-4b-lora-smoke/checkpoint-8` (`adapter_model.safetensors` present). Metered cost of the smoke/prefetch attempts was about $0.19–$0.34 (credits covered; billed $0.00).

**Dataset after agent-threat extension.** 21,579 records (16,182 train / 2,154 val / 3,243 test). Sources unchanged (ealvaradob, darkknight25, 12 Teger gold patterns all in test, OpenAI synthetic, Firecrawl advisories) plus 50 defensive gold examples for ARTEX-style agent threats (`data/generated/agent_threats.jsonl`; ~$0.007 OpenAI). New slugs appear in train and test. System prompt updated.

**Full run (passed, 10:21–10:45 WAT, 2 Dec 2026).** App `ap-8HuGFKe20p3Fk88PgvXwKJ` on 1x H100. Official recipe: 2 epochs, batch 4, accum 4, max_length 4096, packing on, 16,182 train rows → 2,447 packed examples, 306/306 steps. Eval disabled during train; `push_to_hub: false`. Step-1 loss 3.555; step-20 0.551; late-step losses ~0.012; overall `train_loss` 0.1478; final mean token accuracy 0.9947; train_runtime 1,373s (~22.9 min) after load; wall clock 1,431s. Adapters on private volume `halo-teger-ft` at `/checkpoints/teger-qwen3-4b-lora-full/checkpoint-306` (also `checkpoint-300`; earlier 100/200 rotated out by `save_total_limit: 2`). App stopped; no leftover GPU jobs. Held-out eval vs zero-shot Qwen3-4B and the TF-IDF baseline has not been run yet.

**Modal spend (stardukeza, as of 10:45 WAT, 2 Dec 2026).** Workspace metered cost **$2.08** (ephemeral apps; credits applied; billed **$0.00**). This includes prefetch, the successful smoke, earlier short smoke attempts, and the full run. **Did not exceed the $50 soft target.**

