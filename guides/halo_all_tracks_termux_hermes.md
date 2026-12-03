# Halo Competition: enter every track from your phone (Termux + Hermes Agent)

Written 3 Dec 2026 (Africa/Lagos, WAT = UTC+1 = CET) for Duke (`@dukemawex`, Hugging Face `duke01`, Modal workspace `stardukeza`).
Everything here is a plan you run yourself. It contains **no tokens or secret values**; every key is a `<PLACEHOLDER>`. It does **not** contain your personal credits link (keep that private).

Legend: ✅ verified from an official page or by a command this session · ⚠️ UNVERIFIED (reasonable, but not tested on a phone, or an estimate) · 🛑 blocker / needs you.

---

## 0. Read this first (the honest version)

1. **Hermes on Termux is officially flagged "currently broken".** ✅ The official Termux page (https://hermes-agent.nousresearch.com/docs/getting-started/termux) shows a red banner saying the package "does not work reliably right now", only a `canary` APT channel exists (`stable` returns 404), and open bugs include `os.link` missing on Android (#140080 / fix #155843) and a `libpython` clash (#158261 / fix #160975). One user reports the canary runs once the `os.link` handler is widened. So: **try it (Section 5), but have the fallbacks ready** (Section 5.3). You can do every track without an agent by running the commands in this guide yourself; Hermes only saves typing.
2. **22 tracks is really 2 kinds of project.** ✅ Seven optimization (`opt-*`), seven post-training (`ft-*`), seven "best use of <partner>" prizes that are *tickets on a project you already built*, and one AWS "best overall" pick (nothing to enter). You cannot honestly claim a partner you did not use; list only platforms that really ran, and disclose them in the writeup.
3. **Real compute is the limit.** ✅ Halo only runs on H100 / H200 / B200 / B300 / RTX 6000 PRO. Never on the phone. Modal credit is about **$200 per person (~50 H100-hours at ~$3.95/h)** ✅. Our metered Modal spend is already **$44.16** (billed $0, credits) as of 3 Dec 07:08 WAT. Remaining balance: check the Modal dashboard, I could not read it.
4. 🛑 **Three things in the current Teger submission need fixing before it is judged** (details in Section 8.A):
   - **`competition/submission.yaml` still has R5 numbers in the machine fields** (`result.value: 0.9785`, `points` labelled R5, `finetune.command: ...train_r5_modal.py`, `dataset_code: ...build_dataset_r5.py`) while the description says R6. Make them R6 (F1 0.9769).
   - **The public dataset only has the R3 train rows.** R4/R5/R6 gold and the R6 SFT mix (11,009 rows) live only on the Modal volume and this Grok Bot box. The rules require "the full training dataset and the code that generated it" public, and judges read 100 random training rows and retrain the top 5. Publish them (Section 8.A step 3).
   - **The Space heading is "Platforms and spend"; the rules ask for a section called "Platforms used".** Rename it.
5. 🛑 **`setup.sh` was never run and no private repo exists** (`dukemawex/halo-private` does not exist; only the public fork `dukemawex/halo` does). The organizers' GitHub App logs the *private* repo and must be installed on **both** repos. Without it, a fork-only submission can still be judged from the public fork, but uniqueness logs (matters for `opt-*`) are missing. Run `bash setup.sh` once yourself (Section 7).
6. 🛑 **Deadlines you control from your phone:** Discord + credit claims by **Fri 4 Dec 22:23 WAT**; code cutoff **Thu 10 Dec 23:59 WAT** (Section 2).
7. **Before Grok Bot expires**, back up the files that exist only on its box (Section 9).

---

## 1. What I verified, and from where

| Item | Source | Status |
|---|---|---|
| 22 tracks, prizes, timeline, FAQ | https://whitecircle.com/halo/competition (fetched 3 Dec) | ✅ |
| Track IDs, rules, submission format, judging, cutoff | upstream `whitecircle/halo` branch `competition` README (tip `2e91de0e`, 3 Dec), `competition/submission.yaml` template, Terms, Notion participant guide and Credits page (read 2 Dec) | ✅ |
| Hermes install on Termux, providers, skills, CLI | https://hermes-agent.nousresearch.com/docs/... and the repo README (fetched 3 Dec); canary repo reachable, key fingerprint matches | ✅ |
| Hermes runs reliably in Termux | issues #140080, #158261, #160587; docs banner | ⚠️ not tested on a phone |
| `modal`, `whitehalo` inside Termux | not tested | ⚠️ |
| GPU fit for each non-Qwen model on 1 H100 | not run | ⚠️ |

Official links: Competition https://whitecircle.com/halo/competition · Terms https://whitecircle.com/halo/competition/terms.md · Participant guide https://whitecircle.notion.site/Halo-Competition-Participant-Guide-426c3dbe979081339184c8e3efef870d · Credits https://whitecircle.notion.site/426c3dbe9790812b8c90e68c7f968853 · Halo repo https://github.com/whitecircle/halo (branch `competition`) · docs https://whitecircle.com/halo/docs · questions halo@whitecircle.ai.

---

## 2. Dates (all WAT)

| When | What |
|---|---|
| Thu 3 Dec (today) | NVIDIA Brev credit redemption was "under construction until Thursday 3 Dec" ✅ (Credits page). Hugging Face "150 compute credits" were meant to arrive by end of 1 Dec PT; if not on `duke01` billing, ask `#support-huggingface`. |
| **Fri 4 Dec 22:23** | **Join Discord and claim credits** (3 days after the acceptance email sent 1 Dec 22:23 WAT, or the place may go to the waitlist). Use the **same email as on Luma** on every claim form. The credits link in that email is personal: do not paste or forward it. Discord fallback invite from the official guide: https://discord.gg/DTzpkjn6a ⚠️ (prefer the invite in your acceptance email). |
| Wed 9 Dec 15:00 PST = **Thu 10 Dec 00:00** | Meta credit claim form closes (only if you use Meta Model API). |
| **Thu 10 Dec 23:59** | **Cutoff.** Final code must be in the public fork **and** Hub repos public. Push nothing after (GitHub or Hugging Face). Commit dates do not count; they check for commits after. Writeups (Space/Lovable) may still be edited until the competition ends. |
| 11 to 17 Dec | Organizers rerun and judge everything. |
| 18 Dec | Winners announced. |
| 30 Dec 23:59 (UTC-3) | Last day to redeem the Firecrawl coupon. |

Luma's calendar says the event ends 10 Dec 6:00 PM GMT+1. That is the event window, **not** the code cutoff.

---

## 3. The 22 tracks

Prize in every track: **1st $5,000 · 2nd $3,000 · 3rd $1,000**, plus a partner special prize. Overall: **$30k / $15k / $10k**. You may enter as many tracks as you like. One team per track. One branch + one manifest + one `competition/SUBMISSION.md` per main track. Per-track partner prizes below are from the Credits/Prizes Notion pages (read 2 Dec) ⚠️ re-check amounts in Discord if they matter.

### 3.1 Optimization tracks (`opt-*`): make Halo train the model faster or leaner, same training result

| ID | Partner | Model / reference row prefix | Special prize |
|---|---|---|---|
| `opt-gpt-oss` | OpenAI | gpt-oss, rows `gpt-oss-20b-*` | $10k/$5k/$2.5k credits (shared with `ft-gpt-oss`) |
| `opt-gemma` | Google DeepMind | Gemma 4 26B-A4B, rows `gemma4-26b-a4b-*` | $2k/$1k/$0.5k credits (shared) |
| `opt-mistral` | Mistral | Mistral Small 4, rows `mistral-small-4-*`; RL category is offline GRPO | $1k/$0.5k/$0.25k credits |
| `opt-inkling` | Thinking Machines | Inkling 2 Mini / Small, rows `inkling2-*` | $7k/$5k/$3k Tinker credits |
| `opt-meta` | Meta | Muse Glimmer 30B or Muse Spark Open, rows `muse-glimmer-30b-*`, `muse-spark-open-*` | $10k/$5k/$2.5k Meta Model API credits |
| `opt-nemotron` | NVIDIA | Nemotron 3.5 Lightning, rows `nemotron-3.5-lightning-*` | RTX 5080 for the winner |
| `opt-hf` | Hugging Face | parts of Halo built on HF libraries, rows `qwen3-*`, `qwen3.5-*` | $5k/$3k/$2k credits (shared with `ft-hf`) |

**Required:** a change in Halo, measured against your `base_commit` (a whitecircle/halo `competition` commit). Base and yours measured in the same job, same seed and data, **at least 3 repeats** (a few long rows may use 2 with `competition/relaxed_repeats.py`). SFT sweep sequence lengths 1k, 2k, 4k, 8k, 16k, 32k at batch 1 and max batch (long-context rows also 64k and 128k). A missing sweep point means "not judged".
**Judged (100 pts):** 35 end-to-end train-time speed-up (geometric mean over points; within noise = 0) · 20 uniqueness (first to suggest/implement/measure, decided by private-repo logs) · 15 single-step time · 15 lines of code and modularity · 15 writeup. Ranked within one category (data processing, tokenization, `sft-step-time`, `async-rl`, `weight-sync`, `other`) **and one GPU type**.
**Tool:** `scripts/benchmarks/reference/compare.py` (`list`, `show <row>`, `run`, `measure`). It needs `base_commit` to contain the kit: merge the branch tip into your work and move `base_commit` to it (the README shows `git fetch halo competition`).
**Manifest:** fill sections 1-3, 4 (optimization) and 7. `optimization.post` (X post) is optional.
**Realism for a phone + ~$200:** hard. These are systems-engineering races that started 1 Dec; the reference runs are 1 to 8 GPUs per launch. ⚠️ Treat as stretch goals after the `ft-*` tracks.

### 3.2 Post-training tracks (`ft-*`): post-train with Halo so the model gets measurably better at a useful task

| ID | Partner | Model | Special prize | Smallest Halo recipe I found (⚠️ GPU fit not run) |
|---|---|---|---|---|
| `ft-hf` | Hugging Face | any other small HF model (Qwen as example) | $5k/$3k/$2k credits | **DONE: Teger R6, Qwen3-4B LoRA** |
| `ft-mistral` | Mistral | a Mistral model | $1k/$0.5k/$0.25k credits | Ministral-3 3B/8B/14B (dense VLM composite), `examples/sft/ministral3/*` (Halo tested the 8B full fine-tune at ~57 GiB peak reserved per GPU on 8×H200; LoRA needs far less ⚠️) |
| `ft-inkling` | Thinking Machines | Inkling 2 Mini / 2 Small | $7k/$5k/$3k Tinker credits | `examples/sft/inkling2/inkling2-mini-1gpu-lora.yaml` (1 GPU) |
| `ft-gpt-oss` | OpenAI | gpt-oss | $10k/$5k/$2.5k credits | gpt-oss-20b LoRA; shipped recipes are `examples/sft/gptoss/gptoss-20b-*ep*.yaml` (multi-GPU) |
| `ft-meta` | Meta | Muse Glimmer 30B / Muse Spark Open | $10k/$5k/$2.5k Meta API credits | `examples/sft/muse_glimmer/muse-glimmer-30b-ultrachat-lora.yaml` |
| `ft-gemma` | Google DeepMind | Gemma | $2k/$1k/$0.5k credits | `examples/sft/gemma4/gemma4-26b-a4b-ultrachat-ep.yaml` (expert-parallel, multi-GPU) |
| `ft-nemotron` | NVIDIA | Nemotron 3.5 Lightning | RTX 5080 | `examples/sft/nemotron_h/nemotron-3.5-lightning-ep8-lora.yaml` (**8 GPUs**; credit-heavy) |

**Required (everything public at submission):** adapter/checkpoint on the Hub; training recipe (Halo config, seed, command); **the full training dataset and the code that generated it** (including which models/harnesses generated it); eval code + data + **one command that scores a model** + your numbers for base and yours; trajectories if you used an agent; public writeup on a HF Space or Lovable (no sign-in); a **public X post linking to the writeup** (`finetune.post`); model and dataset cards that say it is for the White Circle Halo Competition and was trained with Halo.
**Judged (100 pts, by White Circle + the partner):** 35 objective result on your eval and on **fresh items** · 20 usefulness · 20 data and evals make sense · 25 writeup. Organizer steps in order: rerun base vs yours (3 seeds, same sampling, must match within noise) → fresh items → contamination check (exact + near-dup train vs eval) → short general check (instruction following, knowledge, math, tool use; **clear drop costs points, large drop disqualifies**) → read 100 random training rows → efficiency claims → for the top 5 per track, **retrain from your recipe and seed**.
**Recommendation from the rules:** models under 30B so credits last.

### 3.3 Best-use tracks (tickets on one project; judged subjectively from the writeup's "Platforms used" and the project)

| ID in `partner_tracks` | Partner | What counts | Special prize |
|---|---|---|---|
| `modal` | Modal | Serverless GPUs / sandboxes for your Halo runs | $5k/$3k/$2k credits |
| `baseten` | Baseten | Rollout sandboxes and Model APIs for data generation | $5k/$3k/$2k credits |
| `nebius` | Nebius Token Factory | Synthetic data with open models; judging base vs tuned on the same prompts | $5k/$3k/$2k credits |
| `openrouter` | OpenRouter | Many models behind one API for data generation and judging | $2k/$1k/$0.5k credits |
| `firecrawl` | Firecrawl | Real-world data for datasets/evals, search/Alexandria in RL | 1 month Firecrawl Standard per winner |
| `lovable` | Lovable | A demo/dashboard/tool for Halo users built on Lovable | 3k/1.5k/500 credits |
| `white-circle` | White Circle | White Circle scoring RL trajectories as the reward (`$500` credits) | cash only (no extra listed) |

Plus **AWS "Best overall project"** (AWS picks from all submissions; nothing to enter).
Rules: Halo must be used; every partner you list must be disclosed in the writeup's **"Platforms used"** section ("what ran where, how much"). A platform you do not disclose cannot count.

### 3.4 Credits per person (Credits Notion page, read 2 Dec ⚠️ confirm in Discord)

White Circle $500 (RL reward grading; personal link in the acceptance email) · Modal $200 (claim form; card on file; set a workspace budget) · Baseten $200 (claim form) · Hugging Face 150 compute credits (email/coupon; pause GPU Spaces) · Nebius Token Factory $150 (form → promo code → tokenfactory.nebius.com) · Meta $100 (dev.meta.ai + form, deadline above) · NVIDIA $100 (Brev; opens 3 Dec) · OpenAI $100 (API or Codex link in acceptance email) · Mistral $100 + 2 months Pro (console.mistral.ai, add billing first) · OpenRouter $15 (`openrouter.ai/redeem`) · Lovable 100 credits · Firecrawl 10,000 credits (Settings → Billing → Coupons) · AWS: none for participants. Credits are for competition work only. Set spending limits; some platforms bill the card when credits run out.

---

## 4. What Teger already gives you (reuse map)

| Asset | Where | Reuse for |
|---|---|---|
| Code and configs (public) | https://github.com/dukemawex/halo/tree/competition/teger-ft (fork `dukemawex/halo`, branch `competition`) | every `ft-*` track: copy `train_modal.py` / `train_r6_modal.py`, `eval/run_judge_eval.py`, `scripts/*` |
| Public dataset (R3 snapshot + all eval splits) | https://huggingface.co/datasets/duke01/teger-phishing-r3 (`train_sft.jsonl` 15,910 rows, `test_*`, `gold_test_r2_*`, `ood_hard`, `soc_agentic`, `realworld_test`) | training data and eval for other models; **does not contain R4/R5/R6 gold or the R6 mix yet** |
| Adapters (R3 to R6, tags `r3` `r4` `r5` `r6`; `main` = R6 ckpt-80) | https://huggingface.co/duke01/teger-qwen3-4b-phishing-lora | `ft-hf` (done) |
| Writeup | https://huggingface.co/spaces/duke01/teger-halo-writeup | link from every `ft-*` manifest; add one section per extra model (or one Space each) |
| Modal volume `halo-teger-ft` (workspace `stardukeza`) | `/checkpoints/teger-qwen3-4b-lora-r{3,4,5,6}`, `/teger-ft/data/processed_r6/train.jsonl` (the R6 mix), `/teger-ft/eval_r6*` results | rebuild/publish training rows; compare future runs |
| Eval protocol | greedy decode, `max_new_tokens=768`, bootstrap 95% CI (2000 resamples, seed 42); near-dup = char 3-5gram TF-IDF cosine ≥ 0.9 | reuse unchanged for new models |
| Reports | `teger-ft/reports/*` in the repo (R6 vs R5 vs R4, open benchmarks) | writeup material |

Same task, different base model is allowed ("you can build on anything, as long as the submission uses Halo and the partner's technology"); credit reused work in `builds_on`.

---

## 5. Phone setup (Termux)

### 5.1 Install Termux the right way
Install **Termux from F-Droid** (https://f-droid.org/packages/com.termux/) or its GitHub releases. Do **not** use the Play Store build (outdated). Hermes requires the standard Termux app and prefix `/data/data/com.termux/files/usr`, **arm64 only**, Android API 24+ ✅. Also install **Termux:API** from the same source if you want `termux-open-url`/clipboard ⚠️. In Android settings, exempt Termux from battery optimization. Run `termux-wake-lock` during long sessions (Android may still kill background jobs ✅ per Hermes docs).

### 5.2 One-shot bootstrap
In Termux:

```bash
pkg update -y && pkg install -y curl
curl -fsSL https://raw.githubusercontent.com/dukemawex/halo/phone-guide/guides/termux_bootstrap.sh -o bootstrap.sh
less bootstrap.sh          # read it first
bash bootstrap.sh          # DRY_RUN=1 bash bootstrap.sh  to preview without changing anything
```

The script installs `git gh openssh python jq ripgrep`, installs `huggingface_hub` (gives the `hf` CLI), tries `modal`, clones the fork, writes this guide and the per-track prompts to `~/halo-guide/`, adds the Hermes canary APT repo **with a fingerprint check** (aborts on mismatch), installs `hermes-agent`, and installs a Hermes skill with the competition rules. It never asks for or stores a token. Then you log in yourself (next steps).

### 5.3 Logins (you type these; tokens never go in files in the repo)

```bash
gh auth login -h github.com -p https -w     # device-code flow: opens a code on the phone browser
gh auth refresh -h github.com -s workflow,repo,gist,read:org   # 'workflow' is needed to push Halo's workflow files
hf auth login                                # paste a NEW write token from https://huggingface.co/settings/tokens
modal setup                                  # opens/prints a URL; approve in the phone browser (see below)
modal profile current                        # MUST print: stardukeza
```

- **Modal on a phone:** `modal setup` / `modal token new` prints an auth URL and waits. Long-press the URL → open in your phone browser → approve → return to Termux. Alternative that avoids the flow: create a token in the Modal dashboard (Settings → API Tokens) and run `modal token set --token-id <MODAL_TOKEN_ID> --token-secret <MODAL_TOKEN_SECRET>` (⚠️ confirm flags with `modal token set --help`). Then `modal profile current` must say `stardukeza`. **Never use any other workspace** (our scripts also refuse profiles `dukemawex` and `nikechukwu009`).
- **If `pip install modal` fails in Termux** (gRPC wheels for Android; ⚠️ untested): use a Debian userland instead: `pkg install proot-distro && proot-distro install debian && proot-distro login debian`, then inside run `apt update && apt install -y python3-pip git curl && pip install -U modal huggingface_hub` ⚠️. Everything else in this guide works the same inside it.
- **Secrets for jobs go to Modal, not git:** create them once from the phone, for example
  `modal secret create huggingface-secret HF_TOKEN=<HF_WRITE_TOKEN>`; ✅ pattern from Halo's Modal doc. Our scripts currently read `HF_TOKEN` from the shell environment (`modal.Secret.from_local_environ(["HF_TOKEN"])`); either `export HF_TOKEN=...` in Termux for that session (do not echo it) or change the script to `modal.Secret.from_name("huggingface-secret")`.
- Put API keys in `~/.halo-secrets.env` (`chmod 600`), `source` it when needed, never commit it. Halo's own `.env` is ignored by git.
- **Rotate every token that Grok Bot's box held** once you leave it (HF, GitHub `gh`, Modal, OpenAI, OpenRouter, Firecrawl, Anthropic if any), and create fresh ones for the phone.

### 5.4 Hermes Agent

✅ Install (official Termux path; the bootstrap does this):
```bash
pkg install -y curl gnupg
mkdir -p "$PREFIX/etc/apt/keyrings"
curl -fsSL https://hermes-assets.nousresearch.com/releases/termux/canary/key.asc -o "$PREFIX/etc/apt/keyrings/hermes-agent.asc"
gpg --show-keys --with-fingerprint "$PREFIX/etc/apt/keyrings/hermes-agent.asc"   # must show C572 B5FD D1A2 9CCF A9A9 12B6 840B 0848 E139 156D
printf '%s\n' "deb [signed-by=$PREFIX/etc/apt/keyrings/hermes-agent.asc] https://hermes-assets.nousresearch.com/releases/termux/canary hermes-canary main" > "$PREFIX/etc/apt/sources.list.d/hermes-agent.list"
pkg update && pkg install -y hermes-agent
hermes --version && hermes doctor
```
Facts ✅: package bundles its own Python 3.14, Node, uv, ripgrep, ffmpeg (you do not need Termux's python for Hermes itself); config and data live in `~/.hermes/`; update with `pkg upgrade hermes-agent` (not `hermes update`); no Chromium/Docker/desktop tools on Termux (browser tool only if you `pkg install chromium`, ⚠️ may not exist in the repo); the desktop `install.sh` is **not** the Termux path. The Hermes README mentions a `stable` channel, but its URL returned 404 when I checked.

**Fallbacks if Hermes will not start on your phone** (⚠️ none tested):
1. Use the `proot-distro` Debian from 5.3 and the Linux installer there: `curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash`.
2. Run Hermes on a small remote machine (a $5 VPS) and use Termux only as an SSH client (`pkg install openssh`; the Hermes README says this is a supported pattern).
3. Skip the agent: follow the "Manual commands" under each track.

Configure a model ✅:
```bash
hermes setup            # one question: how do you want to power Hermes?
hermes model            # switch provider/model any time
hermes setup --portal   # Nous Portal (subscription, 300+ models + web/search tools)
```
- Zero-cost start: the setup offers the free `nous/welcome` model (once per OS user) ✅.
- OpenRouter: put `OPENROUTER_API_KEY=<KEY>` in `~/.hermes/.env` (or `hermes config set OPENROUTER_API_KEY <KEY>`; ⚠️ do not paste real keys into chat) ✅. Your $15 Halo OpenRouter credit fits here, and using OpenRouter for Hermes **is** genuine OpenRouter usage you can disclose, but only list what you actually spend.
- Nebius Token Factory: `NEBIUS_API_KEY=<KEY>` (provider `nebius-token-factory`) ✅. Your $150 Token Factory credit covers the agent's tokens and counts as real Token Factory use.
- The model needs **≥ 64K context** ✅. Pick a strong tool-calling model your credits allow (⚠️ I cannot vouch for any specific model's quality).
- Secrets live in `~/.hermes/.env`; other settings in `~/.hermes/config.yaml` ✅.

Tools ✅: a fresh install enables terminal + file tools; `hermes tools` toggles web, browser, code execution, memory, etc. Keep the **local** terminal backend (the commands run in Termux; GPU work goes to Modal through `modal run`). Do not use `--yolo` (it disables dangerous-command prompts).

Give it a task ✅:
```bash
cd ~/halo                      # Hermes auto-reads AGENTS.md in the working directory
hermes --tui                   # interactive; paste a prompt from Section 8
hermes -z "$(cat ~/halo-guide/prompts/ft-hf-finish.txt)"   # scripted one-shot
hermes -c                      # resume the last session
```
Skills ✅: `~/.hermes/skills/<name>/SKILL.md` becomes `/<name>`; the bootstrap installs `halo-competition` with the rules (Section 6). `hermes skills list` shows it. Session files are your **trajectories**; the manifest's `trajectories` field attaches them with secrets removed (only some tracks judge agent use).

---

## 6. Rules your agent must follow (this block is installed as the `halo-competition` Hermes skill)

```prompt:rules
You are helping Duke (GitHub dukemawex, Hugging Face duke01) enter the Halo Competition (White Circle). Today is during 3-10 Dec 2026; all times are WAT (UTC+1). Code cutoff: Thu 10 Dec 2026 23:59 WAT.

Hard rules:
1. Never print, log, commit or paste secrets (tokens, API keys, the personal credits link). Refer to them by env var name only. Never put a secret in a file inside a git repo. Scan before every push: `rg -n "hf_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|ak-[A-Za-z0-9]{10,}" .` must be empty.
2. Heavy work (training, GPU eval, benchmarks) runs on Modal only, workspace `stardukeza` (check `modal profile current` prints stardukeza), detached (`modal run --detach ...`), volume `halo-teger-ft`, image `public.ecr.aws/whitecircle/halo:hopper-1.3.0`, whitehalo==1.3.0. Never run GPU code on the phone. No Hugging Face Jobs unless Duke says so. Before each job state the GPU type, hours and estimated dollars and stay under the ceiling Duke gave; stop apps you started when done; report spend with `modal billing summary`. Do not touch Modal apps you did not start.
3. Git: work in ~/halo (fork dukemawex/halo). Push ONLY to remote `fork` (https://github.com/dukemawex/halo.git), never to `origin` (whitecircle/halo), never open a pull request to whitecircle/halo, never force-push. One push per task unless Duke asks for more. No file over 10 MB, no checkpoints or datasets in git (link them from the Hub), no symlinks, no submodules.
4. `competition/submission.yaml`: add no new keys (a key outside `extra` makes the whole file unreadable), keep value types, keep `final_review: false` and `finetune.post: ""` until Duke pastes the final public X post URL in the chat. Never post to X, Discord, email or any site on his behalf.
5. Fair play: no test or fresh-eval items in training; keep the near-duplicate filter (char 3-5gram TF-IDF cosine >= 0.9) between train and every eval split; do not game benchmarks; report honest numbers including worse ones; disclose every platform actually used (and none that was not) in the writeup's "Platforms used" section.
6. Hugging Face: only push to repos under duke01. Model/dataset/Space cards must say the work is for the White Circle Halo Competition and was trained with Halo. Do not commit to GitHub or Hugging Face after the cutoff.
7. After every step append one line to ~/halo-guide/STATE.md (time, what, result, commit/URL). If interrupted, resume from STATE.md and do not repeat a job that is already running or finished (check `modal app list` first).
8. Ask Duke before: spending beyond the stated ceiling, making any repo/model/dataset public, deleting anything, or any irreversible step.
```

---

## 7. One-time Halo competition setup (team lead only: Duke)

1. 🛑 After Discord + credits: in `~/halo` run
   ```bash
   curl -fsSL https://raw.githubusercontent.com/whitecircle/halo/competition/competition/setup.sh -o setup.sh
   bash setup.sh            # shows what it will create and asks first
   ```
   It creates/reuses your **public fork** (`dukemawex/halo` already exists) and a **private copy** `halo-private` (branch `work`), checks that `gh` has the `workflow` scope, and tells you to **install the competition GitHub App on both repos**. ✅ per the competition README; ⚠️ I did not run it. Only the team lead runs it; no teammates here.
2. Push your final code (and every track branch) to the **public fork** with `git push fork <branch>`. Pull requests to `whitecircle/halo` are not submissions.
3. Keep the repo small (changed files < 100 MB in total) and ≤ 50 branches.

---

## 8. Per-track step-by-step

General per-track loop: (1) branch from `competition` → (2) build/choose data + eval → (3) train on Modal → (4) eval on Modal (greedy, CIs, base vs yours, near-dup checks) → (5) upload adapter + dataset + cards to the Hub (private while working; **public at the end**) → (6) writeup on a Space → (7) fill `submission.yaml` + `SUBMISSION.md` → (8) X post (post-training tracks) → (9) `final_review: true` in the last commit → (10) push once to `fork`.

### 8.A `ft-hf` Teger: finish (do this first; it is a medal-ready entry)

Current state ✅: model `duke01/teger-qwen3-4b-phishing-lora` (`main` = R6 ckpt-80, tags r3/r4/r5/r6), dataset `duke01/teger-phishing-r3`, Space `duke01/teger-halo-writeup`, fork branch `competition` (commit `3bd19042` at 3 Dec), `final_review: false`, `finetune.post: ""`. R6 official F1 0.9769 [0.9707, 0.9826] vs zero-shot 0.856; general_standard 76/90 vs 82/90 base; real-world test R6 0.932 (R5 0.960).

Steps:
1. **Sync the manifest to R6** (🛑 stale R5 fields): in `competition/submission.yaml` set `result.value: 0.9769`, relabel `result.points` to R6 numbers (official F1 0.9769 [0.9707, 0.9826]; benign FPR 0.0108; gold_test_r2 F1 0.9862; ood_hard overall FPR 0.071; soc_agentic F1 0.9364 / FPR 0.100; general_standard 76/90 (R5 76); probe 23/25; real-world F1 0.932). Take every number from `reports/r6_vs_r5_vs_r4.md` and the Space, not from memory, `finetune.command: "modal run teger-ft/train_r6_modal.py"`, `finetune.dataset_code: "teger-ft/scripts/build_dataset_r6.py"`, update `result.conditions` text from R5 to R6. Keep `schema`, key set and types. Add `partner_tracks` only for platforms really used (Section 8.D).
2. **Rename the Space heading** "Platforms and spend" to **"Platforms used"** (keep the content; it already lists Modal, OpenRouter, OpenAI, Firecrawl, Hugging Face, Halo). Edit `index.html`, upload with `hf upload duke01/teger-halo-writeup index.html index.html --repo-type space`.
3. **Publish the full training data** (🛑): add to `duke01/teger-phishing-r3` the R4 gold, R5 SOC gold, R6 gold and the final R6 SFT mix (`data/processed_r6/train.jsonl`, 11,009 rows; the same file is on the Modal volume at `/teger-ft/data/processed_r6/train.jsonl`; the three gold parts are `data/processed_r6/{r4_gold,r5_soc_gold,r6_gold}.unique.sft.jsonl` on the Grok Bot box) with a README note; for third-party general-replay rows (GSM8K MIT, ARC-Easy CC-BY-SA, Dolly CC-BY-SA-3.0) include IDs/seeds and the build script, or the rows with their licenses. Re-run the near-dup/PII scan before upload; keep CC-BY-NC-SA benchmark text **out** (we ran those benchmarks for evaluation only and never copied their text into the dataset).
4. **X post (you post it, I cannot):** copy `~/halo-guide/prompts/x-post-draft.txt` (below), post from your account, then give the URL to Hermes.
5. **Fill the post URL and flip the flag** in the last commit: `finetune.post: "<X_POST_URL>"` and `final_review: true`; `SUBMISSION.md` already names the branch `competition`. Confirm the Space is public with no sign-in, and model + dataset are public.
6. `git push fork competition` **once**, well before the cutoff; verify the raw files on GitHub.

X draft (edit freely; current text, trimmed of internal wording):
```prompt:x-post-draft
I entered the Halo Competition (ft-hf) with Teger: a Qwen3-4B LoRA that flags phishing and social engineering, including lures aimed at AI agents, and returns a JSON verdict with tactics and a short explanation.

Trained with Halo 1.3.0 on 1x H100 (Modal). On a frozen 3,243-example test it reaches phish F1 0.977 [0.971, 0.983] (zero-shot Qwen3-4B: 0.856) with a 1.08% benign false-positive rate and 100% valid JSON. On a harder held-out set (modern, African-context, non-English, agent-intrusion logs) benign FPR fell from 49% to 7.1%. On open benchmarks it beats the base model (UCI SMS 0.963 vs 0.881 F1; spam 0.982 vs 0.872; phishing email 0.971 vs 0.890) with no significant change on three security-knowledge multiple-choice tests (all paired intervals include 0).

Honest limits: general ability 76/90 vs 82/90 for the base; on a new 180-item real-world set the previous round (R5) scored higher than R6 (0.960 vs 0.932).

Model: https://huggingface.co/duke01/teger-qwen3-4b-phishing-lora
Data: https://huggingface.co/datasets/duke01/teger-phishing-r3
Writeup: https://huggingface.co/spaces/duke01/teger-halo-writeup

@WhiteCircleAI #HaloCompetition
```

Hermes prompt:

```prompt:ft-hf-finish
Follow ~/halo-guide/prompts/rules.txt. Task: finish the ft-hf Teger submission in ~/halo (branch competition of fork dukemawex/halo). Do NOT set final_review true or finetune.post yet.
1. Read competition/submission.yaml and competition/SUBMISSION.md. List every field that still carries R5 values (result.value, result.points labels, result.conditions, finetune.command, finetune.dataset_code) and change them to R6 (official F1 0.9769, FPR 0.0108, gold_test_r2 F1 0.9862, ood_hard FPR 0.071, soc_agentic F1 0.9364, general_standard 76/90, probe 23/25, real-world F1 0.932; copy exact values from reports/r6_vs_r5_vs_r4.md; train command modal run teger-ft/train_r6_modal.py; dataset code teger-ft/scripts/build_dataset_r6.py). Add no keys. Validate the YAML with python -c "import yaml,sys;yaml.safe_load(open('competition/submission.yaml'))" (install pyyaml if missing) and show me the diff.
2. Check that the Space https://huggingface.co/spaces/duke01/teger-halo-writeup has a section titled exactly "Platforms used" (it currently says "Platforms and spend"). Prepare the one-line heading fix as a diff for index.html; do not upload until I say yes.
3. Report which training rows are NOT in the public dataset duke01/teger-phishing-r3 (R4 gold, R5 SOC gold, R6 gold, the R6 mix at /teger-ft/data/processed_r6/train.jsonl on Modal volume halo-teger-ft). Propose, do not execute, the upload plan with licenses.
Stop and wait for my approval before any push or upload.
```

Manual equivalents: `git diff`, `python - <<'PY' ... yaml.safe_load ... PY`, `hf upload duke01/teger-phishing-r3 <files> --repo-type dataset`.

### 8.B New `ft-*` tracks with other models (reuse Teger)

Plan per model (⚠️ all GPU-fit/time numbers are estimates; Teger R6 train+eval cost about $3.35 on 1 H100 for a 4B LoRA): copy the Teger recipe, swap the base model and its chat-template markers, train a LoRA on the same public SFT data, eval with the same harness, publish a **new** adapter repo (e.g. `duke01/teger-<model>-lora`).

Common steps (Hermes will do them; manual commands shown):
```bash
cd ~/halo && git fetch fork && git switch -c ft-mistral fork/competition      # one branch per track; repeat with ft-inkling, ft-gpt-oss, ft-meta, ft-gemma
cp teger-ft/train_modal.py teger-ft/train_ft_mistral_modal.py                 # then edit: model id, config path, output dir, GPU type
cp teger-ft/configs/sft-qwen3-4b-lora-r3.yaml teger-ft/configs/sft-ministral3-8b-lora.yaml
# Edit the YAML: model_name_or_path, assistant_message_template (MODEL-SPECIFIC: Ministral uses "[/INST]"),
# lora_target_modules (Ministral LoRA recipe targets only the language model by regex), packing, lr.
# Start from the model's shipped example under examples/sft/<family>/ rather than from scratch.
modal run --detach teger-ft/train_ft_mistral_modal.py      # H100 1x first; do a 20-step smoke before the full run
modal app list; modal volume ls halo-teger-ft /checkpoints
python teger-ft/eval/run_judge_eval.py --model <adapter> --dataset duke01/teger-phishing-r3 --split test   # on Modal, not the phone (see eval_r6_modal.py)
hf repos create duke01/teger-ministral3-8b-lora --private          # public only at the end
```
Data caveat: train on the **R3 public SFT file** (or the R6 mix once published). Eval items must not be in training (keep the ≥ 0.9 near-dup filter). The judges also run a short general check (math, knowledge, instruction following, tool use), so keep the 3,600-row general replay from R6.

Per-model notes (⚠️):
- **`ft-mistral`**: Ministral-3 8B (dense; the 3B is cheaper) via `examples/sft/ministral3/*`. It is a vision-language composite; text rows never touch the vision tower; LoRA regex must hit only `language_model` layers. Confirm with Discord `#support-mistral` that Ministral counts as "a Mistral model" for this track (it should; I did not verify).
- **`ft-inkling`**: Inkling-2-Mini via `examples/sft/inkling2/inkling2-mini-1gpu-lora.yaml` (1 GPU). LoRA trains at EP1 on one card per Halo's footnote ✅. Avoid Inkling-2-Small (needs EP ≥ 2 over frozen quantized experts; burns credits).
- **`ft-gpt-oss`**: gpt-oss-20b LoRA. The shipped recipes are multi-GPU expert-parallel (`...-multinode-ep.yaml`); find the smallest config that fits 1-2 H100 first. LoRA has run on the 20B release per Halo's matrix.
- **`ft-meta`**: Muse Glimmer 30B LoRA (`muse-glimmer-30b-ultrachat-lora.yaml`; dense). Skip Muse Spark Open (Halo only tested it at EP8 on 8× B300).
- **`ft-gemma`**: Gemma 4 26B-A4B (MoE) LoRA via `gemma4-26b-a4b-ultrachat-ep.yaml` (expert-parallel). Needs ≥ 2 GPUs probably; check the model page `agent-docs/models/gemma4.md`.
- **`ft-nemotron`**: Nemotron 3.5 Lightning recipes are `ep8` (8 GPUs). Likely skip unless credits are left over (~8 GPUs × hours).
Suggested order: `ft-mistral` → `ft-inkling` → `ft-gpt-oss` → `ft-meta` → `ft-gemma`. Stop adding tracks when credit or time runs short; a clean, reproducible entry beats a rushed one.

Writeup/X per extra track: reuse the same Space with a section per model, or a new Space each; each manifest's `writeup` must point to a public no-sign-in page. For `finetune.post` each post-training track needs a post URL; ⚠️ whether one post can serve several tracks is unclear: ask `#support` before relying on it.

Hermes prompt (replace MODEL/TRACK):

```prompt:ft-new-track
Follow ~/halo-guide/prompts/rules.txt. Task: prepare a post-training entry for track TRACK (model MODEL) by re-using the Teger recipe, up to but not including any public push.
1. In ~/halo create branch TRACK from fork/competition. Read competition/submission.yaml, teger-ft/train_modal.py, teger-ft/train_r6_modal.py, teger-ft/configs/sft-qwen3-4b-lora-r3.yaml and the Halo example for MODEL under examples/sft/ (and agent-docs/models/<family>.md).
2. Write teger-ft/configs/<track>.yaml and teger-ft/train_<track>_modal.py: model id MODEL, correct assistant_message_template for MODEL's chat format, LoRA targets from the model doc, the public SFT file from duke01/teger-phishing-r3 (train_sft.jsonl). Show me the planned GPU type, hours and cost estimate and wait for my OK.
3. After OK: run a 20-step smoke on 1 H100 (modal run --detach), then the full LoRA run, then the eval with teger-ft/eval/run_judge_eval.py (greedy, max_new_tokens 768, base vs tuned, bootstrap CIs) on test, ood_hard, general_standard on Modal. Never on the phone.
4. Create a PRIVATE HF model repo duke01/teger-<model>-lora, upload the adapter and a model card (says: for the White Circle Halo Competition, trained with Halo 1.3.0; includes base-vs-tuned numbers). Do not make it public.
5. Fill competition/submission.yaml for track TRACK (no new keys, final_review stays false), write competition/SUBMISSION.md naming branch TRACK, update STATE.md. Show me the diff and stop.
```

### 8.C `opt-*` tracks (stretch)

Only attempt after the `ft-*` set, and pick **one or two**:
1. `git fetch origin competition` (remote `origin` = whitecircle/halo), merge the tip into your branch, set `base_commit` to the tip: `git rev-parse origin/competition` (40 hex).
2. List rows: `python scripts/benchmarks/reference/compare.py list` (run inside the Halo image on Modal; ⚠️ needs the image/GPU) and pick a row for your model (e.g. `qwen3-4b-*` for `opt-hf`).
3. Make a *small, original* change (data processing, tokenization, step time, weight sync). Measure base vs yours in one job with `compare.py run`, ≥ 3 repeats, all required sweep points. Commit `result.json`; fill `result`, `artifacts`, `run.*`, `optimization.*` per the README table.
4. Uniqueness is decided by private-repo logs: push early and often to the **private** copy (the App copies up to 50 branches about every 30 min).
Realistic risk: heavy GPU time, narrow window; plugging in an existing library earns less uniqueness credit.

```prompt:opt-track
Follow ~/halo-guide/prompts/rules.txt. Task: scope an optimization entry for track TRACK. Do not run any GPU job yet.
1. git fetch origin competition; show git log --oneline origin/competition -5 and the CHANGELOG lines in README ("Changes since Dec 1").
2. Read README sections "Tracks" and "Measuring an optimization", agent-docs/optimization/reference-benchmarks.md, and run (inside the Halo image on Modal only) compare.py list to pick the rows for TRACK.
3. Propose THREE candidate changes (small, original, correctness-preserving) with expected gain, files touched, risk, and measured-cost estimate in H100-hours and dollars. Recommend one. Stop and wait for my approval.
```

### 8.D Best-use tickets (same project, honest)

| Ticket | Already true for Teger? | Cheap honest way to earn it |
|---|---|---|
| `modal` | ✅ all training/eval ran on Modal (stardukeza) | list it; state GPU type and hours |
| `firecrawl` | ✅ read public advisories; built the 180-item real-world test (6 Scamwatch quotes) | list it; say the real-world split is only 6 official quotes + 174 Nazario emails |
| `openrouter` | ✅ Llama 3.3 70B wrote the ood_hard synthetics via OpenRouter (63 calls, about $0.05, `reports/openrouter_ood_hard_usage.json`). Plus Claude Sonnet 4.5 for part of the R5 train gold (about $1.09, per the Space's own spend section). Small but real. | list both amounts as the Space does; using OpenRouter for Hermes itself would add real use |
| `nebius` | ❌ | use Token Factory as a judge of base-vs-tuned answers on e.g. 200 prompts (needs `NEBIUS_API_KEY` from the $150 credit), publish the comparison, then list it |
| `baseten` | ❌ | generate extra non-English benign data with a Baseten Model API, filter by near-dup, retrain only if it fits; or skip |
| `lovable` | ❌ | build a small demo page ("paste a message, see base vs Teger") on Lovable; link from the Space; list it |
| `white-circle` | ❌ | requires RL with White Circle scoring trajectories ($500 credit); only if time remains |

AWS best-overall: nothing to do.

```prompt:best-use
Follow ~/halo-guide/prompts/rules.txt. Task: audit which partner platforms the Teger project REALLY used, from STATE.md, reports/, teger-ft/ scripts, and the Space text. For each of modal, firecrawl, openrouter, nebius, baseten, lovable, white-circle output: used? evidence (file/line or log), amount, and the exact sentence for the writeup's "Platforms used" section. Recommend partner_tracks entries for competition/submission.yaml (only platforms with evidence). Do not edit files or push.
```

### 8.E After everything: the final submit checklist

- [ ] For each entered track branch: `competition/submission.yaml` valid YAML, correct track ID spelling, `partner_tracks` only for used platforms, `writeup` public URL, `finetune.post` (post-training) filled, `final_review: true` **only in the final commit**, `SUBMISSION.md` names the branch.
- [ ] HF model + dataset public, cards say "White Circle Halo Competition" and "trained with Halo"; Space opens with no sign-in; X posts public.
- [ ] No secrets, no file > 10 MB, no checkpoints/datasets in git.
- [ ] `git push fork <branch>` done and verified at `https://raw.githubusercontent.com/dukemawex/halo/<branch>/competition/submission.yaml`.
- [ ] Private copy `halo-private` also has the latest commit (public code must match private code or they flag a mismatch).
- [ ] Nothing pushed to GitHub or Hugging Face after 10 Dec 23:59 WAT.

---

## 9. Before Grok Bot expires (save these)

Only on the Grok Bot box today (check with `git status`; not on the Hub): `/workspace/halo/teger-ft/data/` (`processed_r6/`, `r4_gold/`, `r5_soc/`, `r6/` with gold, general replay, real-world and benchmark raw files), `reports/` (many raw metric files), `drafts/x-post.txt`. Scripts under `teger-ft/` are already in the fork. The R6 train file and checkpoints are safe on the Modal volume `halo-teger-ft`. Ask Grok Bot (before it expires) to: (a) upload the R4/R5/R6 training rows to `duke01/teger-phishing-r3`, (b) push `reports/` + `guides/` to the fork, (c) tar the rest to a **private** repo/dataset. Rotate all tokens after.

---

## 10. Key IDs

| Thing | Value |
|---|---|
| GitHub fork | https://github.com/dukemawex/halo (branches: `competition`, `phone-guide`) |
| Upstream (never push) | https://github.com/whitecircle/halo (`competition`) |
| HF model | https://huggingface.co/duke01/teger-qwen3-4b-phishing-lora (`main` = R6 ckpt-80; tags r3 r4 r5 r6) |
| HF dataset | https://huggingface.co/datasets/duke01/teger-phishing-r3 |
| HF Space (writeup) | https://huggingface.co/spaces/duke01/teger-halo-writeup |
| Modal workspace / volume | `stardukeza` / `halo-teger-ft` (v2) |
| Halo image / package | `public.ecr.aws/whitecircle/halo:hopper-1.3.0` / `whitehalo==1.3.0` |
| Team lead | `@dukemawex` |
| Base model (Teger) | `Qwen/Qwen3-4B-Instruct-2507` |
| Eval protocol | greedy, `max_new_tokens=768`, bootstrap 2000 resamples seed 42 |

---

## 11. Unverified list (check these first if something fails)

- Hermes canary package actually running on your phone (docs say broken; known bugs open).
- `pip install modal` / `huggingface_hub` / `hf` on Termux (gRPC/Rust wheels), `proot-distro` fallbacks.
- `modal token set` flag names (run `--help`).
- GPU fit and wall-time for Ministral-3, Inkling-2-Mini, gpt-oss-20b, Glimmer-30B, Gemma-4-26B-A4B on 1 to 2 H100.
- Whether Ministral counts as "a Mistral model" for `ft-mistral`, and whether one X post may serve several tracks.
- Per-partner prize amounts and credit amounts (from Notion pages read 2 Dec).
- That the GitHub App is installed on your fork; `setup.sh` was not run.
- Remaining Modal credit (dashboard).
