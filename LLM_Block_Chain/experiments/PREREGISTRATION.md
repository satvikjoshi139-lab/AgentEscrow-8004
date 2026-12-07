# Pre-Registration: Threat/Incentive Simulation & Output-Equivalence Evaluation

**Date Registered:** 2026-12-06  
**Repository Commit Baseline:** `6f032bbecb6af2b146d094793c76066517ecb7d8` (`v2-real-registry-deployed`)  
**Rule Commitment:** All negative, null, and inconclusive results will be reported verbatim. No claims will be drawn from fewer than `30` samples per condition. Every dataset will be labeled (`MEASURED-LIVE`, `SIMULATED`, `SYNTHETIC`, or `PUBLISHED`), and summary tables will report `n`, `mean`, `std`, `median`, and `95%` bootstrap confidence intervals.

---

## Study 1 — Optimistic Verification Threat & Incentive Simulation (`SIMULATED`)

### 1. Hypotheses
- **H1.1 (Cheating Deterrence Threshold):** For a fixed bounty reward $R$, rational agent cheating becomes unprofitable when expected slash loss exceeds net cheating gain, i.e. $p(R + B) > \Delta k$, and strictly negative relative to outside zero payoff when $B > \frac{1-p}{p} R$.
- **H1.2 (Challenger Liveness Threshold):** Honest verification policing by an independent challenger is only economically viable when expected challenger slash payoff exceeds challenge cost $c$, i.e. $p \cdot \alpha B > c$ (equivalently $B > \frac{c}{\alpha p}$). At low bond-to-cost ratios ($B \ll c / (\alpha p)$) or zero bond ($B = 0$, as in the current unbonded `AgentEscrow.sol` prototype), challenger participation collapses and safety degrades to $1 - q_{\text{cheat}}$.
- **H1.3 (Null / Adversarial Regime):** Even when $B$ satisfies both bounds for non-colluding actors, verifier laziness ($c_{\text{verify}} > 0$ with $0$ audit penalty) or verifier collusion ($B$ shared or rebated off-chain) restores cheating profitability unless independent third-party challenging remains permissionless and profitable.

### 2. Design, Sample Size & Sweep Grid
- **Label:** `SIMULATED` (Monte Carlo + analytical closed-form comparison via `threat-model/incentives.py`).
- **Fixed Baseline Parameters:**
  - Bounty reward $R \in \{0.0001\text{ ETH}, 0.001\text{ ETH}\}$ ($0.0001\text{ ETH}$ matches Base Sepolia live experiment bounty reward)
  - Honest inference cost $k_{\text{honest}} = 0.00001\text{ ETH}$, cheating inference cost $k_{\text{cheat}} = 0.000001\text{ ETH}$ ($\Delta k = 0.000009\text{ ETH}$)
  - Challenger share of slashed bond $\alpha = 0.5$ (remaining $(1-\alpha)B$ burned/refunded to prevent self-slashing arbitrage)
- **Sweep Grid:**
  - Bond $B \in \{0, 0.00005, 0.0001, 0.0002, 0.0005, 0.001, 0.002, 0.005\}\text{ ETH}$ (`8` levels, including $B=0$ representing current unbonded prototype)
  - Detection probability $p \in \{0.1, 0.25, 0.5, 0.75, 0.9, 0.95\}$ (`6` levels)
  - Challenge gas + re-execution cost $c \in \{0.00001, 0.00005, 0.0001, 0.0003\}\text{ ETH}$ (`4` levels)
- **Sample Size per Cell:** `n = 200` stochastic episodes per $(B, p, c)$ condition (`192` cells at $R = 0.0001\text{ ETH}$ = `38,400` simulated episodes; fixed PRNG `seed = 42`), exceeding the `>= 30` minimum per condition.

### 3. Metrics & Statistical Plan
- Per `(B, p, c)` cell (`n = 200`):
  - Empirical dishonest agent net payoff (`mean`, `std`, `median`, `95%` bootstrap CI over `1,000` resamples)
  - Empirical rational challenger net payoff (`mean`, `std`, `median`, `95%` bootstrap CI)
  - Empirical attack deterrence rate (`P(cheating unprofitable)`), challenger activation rate, and system safety rate (`fraction of cheated tasks caught or deterred`)
- Outputs: `threat-model/out/incentives_sensitivity.csv` and `threat-model/out/incentives_sensitivity.png`.

---

## Study 2 — Output-Equivalence Evaluation (`MEASURED-LIVE` + `SYNTHETIC` task suite)

### 1. Context & Problem Statement
Prior `MEASURED-LIVE` determinism runs (`experiments/determinism_summary.csv`, `n = 20` runs × `5` prompts on `openai/gpt-oss-20b`, `temperature=0`, `seed=42`) showed `0.0` exact-hash mismatch on `arith`, `fact`, `code`, and `creative` (short/4-line) outputs, **but a `0.55` mismatch rate (`4` distinct hashes across `20` runs) on `summary`**. Thus exact canonical hashing rejects valid paraphrased or non-deterministic free-form outputs.

### 2. Hypotheses
- **H2.1 (Exact & Normalized Hash Collapse on Paraphrases):** Both exact-hash (`a`) and normalized-text-hash (`b`) checkers achieve near-zero false-accept rate (FAR) on wrong outputs, **but high false-reject rate (FRR)** on paraphrased-correct outputs across `summary`, `open-ended`, and `factual` prose.
- **H2.2 (Embedding/Similarity vs Subtly Wrong Outputs):** Cosine similarity (`c`) reduces paraphrase FRR compared to exact hashing on free-form tasks, **but suffers elevated FAR on subtly wrong outputs** (e.g., off-by-one arithmetic, negated factual claims, subtle logic bugs) that share high lexical/semantic overlap with gold answers.
- **H2.3 (Task-Specific Checker Superiority & Open-Ended Failure):**
  - Deterministic unit-test execution (`e`) achieves the lowest combined FAR/FRR on `code` tasks.
  - Rubric-based LLM judging (`d`) outperforms surface similarity on `summarization` and `factual` tasks, **but may still show unreliable calibration on open-ended writing** (high variance / null separation between subtly weak and valid outputs).

### 3. Dataset, Split & Capped Groq Budget Amendment (Amended 2026-12-06)
- **Quota Amendment Rationale:** Under Groq free-tier limits (`30 req/min`, `1,000 req/day`), `200` tasks × `4` classes × `5` outputs × Groq calls (`4,000`+ calls) would require `4–6` days. To stay strictly within `<= 900` Groq calls/day while keeping `>= 30` samples per `(task_type, condition)` in the held-out test split, we amend Phase 2 to generate **`3` outputs per class per task** (`200 × 4 × 3 = 2,400` outputs total; `100` tasks/split × `3` = **`60` samples per `(task_type, class)` cell in held-out test**, `>= 30`), using Groq selectively:
  - `correct`: deterministic gold answer / unit-test-verified code solution (`0` Groq calls).
  - `paraphrased_correct`: `3` Groq calls per task across all `200` tasks with temperature variation (`600` Groq calls).
  - `subtly_wrong`: programmatic edits (`3`/task) for `arithmetic`, `factual`, and `code` (`0` Groq calls); Groq generation (`3`/task) for `summarization` (`40` tasks) and `open_ended` (`40` tasks) (`240` Groq calls).
  - `clearly_wrong`: programmatic corruptions (cross-task answer swap, truncation, empty, random text) (`0` Groq calls).
  - **Total Generation Budget:** **`840` Groq calls** (`<= 900` daily cap), checkpointed after every single call to append-only `eval/outputs.jsonl` so zero work is lost if throttled.
- **Tasks (`eval/tasks.jsonl`):** `200` tasks (`40` per type across `arithmetic`, `factual`, `code`, `summarization`, `open_ended`), each with `id`, `type`, `prompt`, `gold_answer` (plus `unit_tests` for `code` and `rubric` for all tasks).
- **Split:** Stratified `50/50` split (`100` tune / `100` held-out test, `20` per category per split) with fixed `seed = 42`.
- **Ground-Truth Label Spot-Check:** A second pass will spot-check `10%` of generated rows (`240` rows stratified across types/classes) and report exact inter-pass agreement.

### 4. Metrics & Held-Out Reporting
- Tune threshold selection strictly on the `tune` split (`seed=42`).
- Held-out `test` split reporting per checker (`a`–`e`) and per task category (`>= 30` samples per evaluated cell):
  - False-Accept Rate (FAR) on `[subtly_wrong, clearly_wrong]` and False-Reject Rate (FRR) on `[correct, paraphrased_correct]`
  - ROC curves + ROC-AUC (with `95%` bootstrap CI)
  - Checker cost: API calls per check and latency (`mean`, `std`, `median`, `95%` bootstrap CI)
  - Explicit identification of task types where no checker achieves reliable verification (pre-registered threshold: failing `FAR <= 0.10` and `FRR <= 0.15` simultaneously on held-out test).
- **Result Files:** Append-only new files `experiments/equivalence_raw.csv` and `experiments/equivalence_summary.csv` (never overwriting existing CSVs).

---

### 5. Statistical & Threat-Realism Amendment (Amended 2026-12-06 Prior to Checker Evaluation)
- **Cluster Bootstrap (Task-Level Resampling):** Because the `3` outputs per class generated for the same task share prompt structure, difficulty, and gold answer, outputs within a task are non-independent. All `95%` bootstrap confidence intervals (`n_boot = 1,000`) therefore resample **tasks with replacement** (`task_id` clusters) rather than individual output rows.
- **Strict Split Isolation:** All tunable hyperparameters (specifically `tfidf_cosine` acceptance thresholds and IDF vocabulary statistics) are fit exclusively on the `tune` split (`seed=42`). The `test` split is touched strictly once for final held-out reporting.
- **Adversary Realism Caveat:** Programmatic `subtly_wrong` mutations (`arithmetic`, `factual`, `code`) and all `clearly_wrong` corruptions represent a cleaner, more structured adversary than organic unprompted LLM hallucinations (`summarization` `subtly_wrong` rows were Groq-generated; `open_ended` and the Groq LLM-judge checker are deferred until Groq TPD quota resets).
- **Checker Package Availability:** Neither `sentence-transformers` nor `scikit-learn` is installed in `.venv`; therefore checker `(c)` uses a local pure-NumPy word+character n-gram TF-IDF cosine similarity scorer instead of downloaded neural embeddings.
- **Preliminary Output Artifacts:** Stored in `experiments/equivalence_raw.csv`, `experiments/equivalence_summary_v1.csv`, `eval/label_audit.csv`, and `results/`.

---

### 6. Adversary Ladder, Disaggregated Reporting & Economics Amendment (Registered 2026-12-06 on `adversary-ladder`)
- **New `SYNTHETIC` Adversarial Classes:**
  - `plausible_wrong` (designed-for adversary: wrapper templates around perturbed numeric answers or `factual` `subtly_wrong` distractors, included in `"hardened"` rule tuning).
  - `evasive_wrong` (**HELD-OUT** adversary: novel distractor/negation phrasings never exposed during any tuning, threshold selection, or rule design step).
- **Hypotheses:**
  - **H-A:** An extraction rule selected on `tune` including `plausible_wrong` achieves near-`0` FAR on `plausible_wrong`.
  - **H-B:** That same rule fails (`FAR` near `1.0`) on the held-out `evasive_wrong` adversary.
  - **H-C:** `code_unit_tests` remains exact (`FRR_correct=0`, `FRR_paraphrased=0`, `FAR=0`) on `code`.
- **Statistical & Hygiene Rules:**
  - Cluster bootstrap resamples `task_id` clusters with replacement for **`2,000` resamples** at **`seed = 42`**.
  - Thresholds and extraction rule variants are chosen strictly on the `tune` split only.
  - **Strict Reporting Rule:** FRR is reported **only** as separate `FRR_correct` and `FRR_paraphrased` (never pooled); ROC-AUC is reported **only** for continuous-score checkers (`tfidf_cosine` and future embeddings), with `NaN` for all binary checkers (enforced automatically by `eval/guard_tables.py`).
  - Programmatic adversaries remain an easier adversary than adaptive LLM adversaries.
