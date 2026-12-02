# Strict-judge review (Halo ft-hf, after limitations pass)

Ranked by likely judging cost. Official process: rerun eval on base and checkpoint, 3 seeds; fresh items; exact and near-duplicate contamination; general-ability check; 100-row data review; top-5 retrain.

1. **Judge eval path (was broken, now fixed).** The first public `run.command` / `finetune.eval_command` called `compile_r3_report.py`, which is not a score-a-model command and is not present at official `base_commit`. Replaced with `teger-ft/eval/run_judge_eval.py`, which downloads only public Hub artifacts and writes metrics outside the repo. `teger-ft/` still cannot exist on an unmodified official `base_commit` (this is an ft addition); judges must run the command from the submission checkout. A public-artifact Halo 1.3.0 / 1× H100 rerun produced three byte-identical n=32 greedy smokes and original-test F1 0.9749 vs the volume eval 0.9753 (Δ=0.0004, inside the CI). gold_test_r2 F1 matched at 0.9767.

2. **Repeats / 3 seeds (mitigated, still a reporting gap).** Official ft language asks for 3 seeds. Decoding is greedy, so seeds would match (confirmed: three smokes, identical SHA-256). We keep `repeats: 1` and report bootstrap 95% CIs instead of switching to sampling. Not disqualifying if the judge accepts deterministic eval plus CIs.

3. **Same-author gold_test_r2 (not text-contaminated, still in-generator).** n=132, max char cosine vs train 0.59, zero near-dups, but written by the same gpt-4.1-mini pipeline as gold train. R3 vs zero-shot phish F1 CIs overlap; tactic micro-F1 does not. Benign FPR 2/24 has a wide CI. A judge will likely want a fresh, independently sourced item set (they will also run one).

4. **Near-duplicates on the frozen original test (now measured; headline ranking holds).** 0 exact and 0 template-key copies; 259/3,243 items at char cosine ≥ 0.95 (40 at ≥ 0.99, 1 at ≥ 1.0), mostly shared ealvaradob templates. Clean-subset R3 F1 0.9738 [0.9669, 0.9802] on n=2,984; gain vs zero-shot and TF-IDF unchanged. We did not un-freeze the official split.

5. **R3 vs R1 on the original test is not resolved at 95%.** F1 0.975 [0.969, 0.981] vs 0.969 [0.963, 0.976]. The case for R3 is gold/tactic recovery, not a clearly significant original-test improvement.

6. **Modest general-ability drop.** Probe 23/25 vs 24/25 zero-shot. Standard 90-item set: 79/90 vs 82/90 (GSM8K 42/50 vs 43/50, ARC-Easy 37/40 vs 39/40). A clear but small drop can cost points; it is not a large drop that should disqualify. No retraining.

7. **Small or weak slices.** gold_test_r2 n=132; benign n=24 (FPR 2/24); original-test agent-threat n=9; one remaining Teger gold miss (trust_transfer, `teger-gold-TP-0008`). No calibration.

8. **OOD is licence-clean but easy / not modern.** 400-item SpamAssassin sample: R3 F1 0.970 ties TF-IDF and beats zero-shot 0.899. Not African-context or non-English (Africa smishing Hub licence is `other`). No independently sourced modern phishing set.

9. **Public retrain is not byte-identical.** 10 licence-unverified advisory rows were in training and are omitted from the public dataset.

10. **Do not retrain.** Nothing here is disqualifying. Remaining items that need Duke: public writeup URL, X post, then `final_review: true`; optional harder OOD or more general-ability work if he wants it before the cutoff.
