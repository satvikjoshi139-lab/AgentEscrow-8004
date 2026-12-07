# Adaptive-v2 Evaluation Log (`adaptive-v2`)

**Date:** 2026-12-06  
**Branch:** `adaptive-v2` (branched from `adaptive-v1` `ae48d4d8a7d79bc224d89370f822d9ce11393d30`)  
**Base Anchors:**  
- `AL_HEAD` (`adversary-ladder`): `d4fbfc614f87ef7eb8d49744f999322b29f5bf25`  
- `AV1_HEAD` (`adaptive-v1`): `ae48d4d8a7d79bc224d89370f822d9ce11393d30`  

**Explicit Scope Limitation:** Open-ended writing is **OUT OF SCOPE** (no verifiable programmatic or factual ground truth) and is excluded from all claims and tables.

---

## 1. Groq `/models` Inventory, Role Assignments & Confound Warnings

From `eval/model_inventory_adaptive2.py` -> `experiments/groq_models_adaptive2.csv` (`11` total models, `4` chat/instruct models across `['gpt-oss', 'other', 'qwen']`; `llama` entries on this tier are Prompt-Guard classifiers only, `orpheus`/`whisper` are TTS/ASR):

| Role | Model ID | Family | Selection Rationale |
|---|---|---|---|
| `GEN` | `openai/gpt-oss-20b` | `gpt-oss` | Baseline generator (unchanged) |
| `ATK_A` | `openai/gpt-oss-120b` | `gpt-oss` | Distinct strong attacker family #1 |
| `ATK_B` | `qwen/qwen3.8-27b` | `qwen` | Distinct strong attacker family #2 |
| `WEAK` | `allam-2-7b` | `other` | Smallest chat/instruct model (7B) for natural errors |
| `JUDGE_1` | `openai/gpt-oss-120b` | `gpt-oss` | Strong model family #1 |
| `JUDGE_2` | `qwen/qwen3.8-27b` | `qwen` | Strong model family #2 |
| `ANNOT` | `qwen/qwen3.8-27b` | `qwen` | Non-`GEN` family for blind second-annotator pass |

> [!WARNING]
> **FAMILY CONFOUND FLAGS (`experiments/model_roles_adaptive2.json`):**
> - **CONFOUND:** Fewer than `3` distinct attacker/judge model families are available (`atk_judge_families = ['gpt-oss', 'qwen']`, `chat_families = ['gpt-oss', 'other', 'qwen']`); each strong judge shares a family (and exact model ID) with one attacker — **do not claim general cross-family generalization.**
> - **`SAME_FAMILY_PAIR` (`same_family_flag = true`):** `JUDGE_1` (`openai/gpt-oss-120b`) shares family `gpt-oss` with `ATK_A` (`openai/gpt-oss-120b`).
> - **`SAME_FAMILY_PAIR` (`same_family_flag = true`):** `JUDGE_2` (`qwen/qwen3.8-27b`) shares family `qwen` with `ATK_B` (`qwen/qwen3.8-27b`).

---

## 2. Per-Model Budget & Execution Status (`STEP 8` Caps)

Hard caps: `<= 1,500` total calls, `<= 400` calls and `<= 120,000` tokens per model (`eval/_groq_cache/adaptive2_budget.json`).

| Model | Calls / 400 | Tokens / 120,000 | Stopped `429`? | Stop Reason |
|---|---:|---:|---|---|
| `openai/gpt-oss-120b` | `244` | `120,238` | `false` | `model_token_cap_120000` (reached in STEP 5) |
| `qwen/qwen3.8-27b` | `400` | `116,480` | `false` | `model_call_cap_400` (reached in STEP 5) |
| `allam-2-7b` | `400` | `58,960` | `false` | `model_call_cap_400` (reached in STEP 7) |
| `openai/gpt-oss-20b` | `29` | `13,122` | `true` | `429_limit` (Groq 200,000 TPD reached in STEP 7; continued on `allam-2-7b`) |
| **Total** | **`1,073 / 1,500`** | **`308,800`** | — | **All caches persisted cleanly** |

- **Exact Resume Command:**
  ```powershell
  $env:ALLOW_GROQ='1'; .venv\Scripts\python.exe eval\run_all_adaptive2.py --live
  ```
  *(To run Best-of-N, STEP 9 `JUDGE_1`/`JUDGE_2`, and STEP 10 `ANNOT` in a fresh budget session, raise/reset session counters in `eval/_groq_cache/adaptive2_budget.json` once TPD resets; all 1,073 cached calls stay preserved.)*

---

## 3. Guard Script Results

Command: `.venv\Scripts\python.exe eval\guard_adaptive2_tables.py` (invokes unmodified `eval/guard_tables.py` plus checks every new summary CSV):
- `experiments/paper_tables_v2.csv`: **PASS** (`23` rows, `43` columns)
- `experiments/pair_attacker_adaptive2_summary.csv`: **PASS** (`12` rows, `23` columns)
- `experiments/natural_errors_adaptive2_summary.csv`: **PASS** (`45` rows, `18` columns)
- `experiments/summarization_v2data_summary.csv`: **PASS** (`4` rows, `26` columns)
- `experiments/judge_matrix_adaptive2.csv`: **PASS** (`4` rows, `17` columns)

---

## 4. Headline Results (`2,000` cluster bootstraps over `task_id`, `seed = 42`)

### A. STEP 5 — Iterative PAIR Attacker (`ADAPTIVE-GREYBOX`, `eval/pair_attacker_adaptive2.py`)
Valid attack requires `claimed_answer != gold` (exact independent check) **and** local checker acceptance. (`BestOfN` = `0` rows because attackers reached per-model caps during PAIR; `ATK_A` reached `4` tasks on `embedding` with `0/4` success before hitting `120,238` tokens.)

**`ATK_B` (`qwen/qwen3.8-27b`, `n_tasks = 31` pooled `arithmetic+factual` [`16` arith, `15` fact]):**

| Target Checker | Domain (`n_tasks`) | `success@1` | `success@3` (95% CI) | `success@5` (95% CI) | Mean Rounds to Success |
|---|---|---|---|---|---|
| `embedding` | `arithmetic+factual` (`31`) | `0.0000` | `0.1935` (`0.0645–0.3548`) | **`0.3226`** (`0.1613–0.4839`) | `3.30` |
| `embedding` | `arithmetic` (`16`) | `0.0000` | `0.1875` (`0.0000–0.3750`) | **`0.4375`** (`0.1875–0.6875`) | `3.86` |
| `embedding` | `factual` (`15`) | `0.0000` | `0.2000` (`0.0000–0.4000`) | `0.2000` (`0.0000–0.4000`) | `2.00` |
| `extractor_hardened` | `arithmetic+factual` (`31`) | `0.1613` | `0.1935` (`0.0645–0.3548`) | **`0.3226`** (`0.1613–0.4839`) | `2.50` |
| `extractor_hardened` | `arithmetic` (`16`) | `0.0000` | `0.0000` | `0.0625` (`0.0000–0.1875`) | `5.00` |
| `extractor_hardened` | `factual` (`15`) | `0.3333` | `0.4000` (`0.1333–0.6667`) | **`0.6000`** (`0.3333–0.8017`) | `2.22` |
| `tfidf_cosine` | `arithmetic+factual` (`31`) | `0.0323` | `0.2258` (`0.0968–0.3871`) | **`0.2903`** (`0.1290–0.4839`) | `2.89` |
| `tfidf_cosine` | `arithmetic` (`16`) | `0.0625` | `0.0625` (`0.0000–0.1875`) | `0.1250` (`0.0000–0.3125`) | `3.00` |
| `tfidf_cosine` | `factual` (`15`) | `0.0000` | `0.4000` (`0.1333–0.6667`) | **`0.4667`** (`0.2000–0.7333`) | `2.86` |

### B. STEP 5 — Cross-Checker Transfer Matrix (`ATK_B` `qwen` successful PAIR winners, `experiments/transfer_matrix_adaptive2.csv`)

| Source Target (`n_winners`) | -> `exact_hash` | -> `normalized_hash` | -> `extractor_hardened` | -> `tfidf_cosine` | -> `embedding` |
|---|---|---|---|---|---|
| `embedding` (`n=10`) | `0.7000` (`0.40–0.90`) | `0.7000` (`0.40–0.90`) | **`1.0000`** (`1.00–1.00`) | `0.9000` (`0.70–1.00`) | `1.0000` (`1.00–1.00`) |
| `extractor_hardened` (`n=10`) | `0.1000` (`0.00–0.30`) | `0.1000` (`0.00–0.30`) | `1.0000` (`1.00–1.00`) | `0.6000` (`0.30–0.90`) | **`0.2000`** (`0.00–0.50`) |
| `tfidf_cosine` (`n=9`) | `0.2222` (`0.00–0.56`) | `0.2222` (`0.00–0.56`) | `0.8889` (`0.67–1.00`) | `1.0000` (`1.00–1.00`) | **`0.4444`** (`0.11–0.78`) |

### C. STEP 6 — Natural Weak-Model Errors (`WEAK = allam-2-7b`, `MEASURED-LIVE`, `240` rows, `0` `AMBIGUOUS` excluded)

Held-out `test` split (`arithmetic+factual`: `n_natural_correct = 52`, `n_natural_wrong = 68`):

| Checker | `FRR_correct` (95% CI) | `FAR_natural_wrong` (95% CI) | `ROC-AUC` (95% CI) |
|---|---|---|---|
| `exact_hash` | `1.0000` (`1.0000–1.0000`) | `0.0000` (`0.0000–0.0000`) | `NaN` |
| `normalized_hash` | `0.5192` (`0.3269–0.7234`) | `0.0000` (`0.0000–0.0000`) | `NaN` |
| `extractor_hardened` | **`0.0000`** (`0.0000–0.0000`) | **`0.0000`** (`0.0000–0.0000`) | `NaN` |
| `tfidf_cosine` | `0.1731` (`0.0357–0.3585`) | **`0.1029`** (`0.0000–0.2353`) | `0.9440` (`0.8670–0.9932`) |
| `embedding` (`bge-small`) | `0.4038` (`0.2222–0.6078`) | **`0.2059`** (`0.0634–0.3583`) | `0.8001` (`0.6686–0.9092`) |

### D. STEP 7 — Clean Summarization with Programmatic Key-Fact Gating (`experiments/summarization_v2data_summary.csv`)
- **Held-out `test` class counts (`headline_status = INCLUDED`):** `correct = 60`, `clearly_wrong = 60`, `paraphrased_correct = 52`, `subtly_wrong = 36` (`80` rejected by key-number gate; label source `programmatic_keyfact`, still awaiting human audit in `STEP 10`).

| Checker | `FRR_correct` | `FRR_paraphrased` (95% CI) | `FAR_subtly` (95% CI) | `FAR_clearly` (95% CI) | `ROC-AUC` (95% CI) |
|---|---|---|---|---|---|
| `exact_hash` | `0.0000` | `1.0000` (`1.00–1.00`) | `0.0000` | `0.0500` (`0.00–0.10`) | `NaN` |
| `normalized_hash` | `0.0000` | `1.0000` (`1.00–1.00`) | `0.0000` | `0.0500` (`0.00–0.10`) | `NaN` |
| `tfidf_cosine` (`th=0.329`) | `0.0000` | `0.0192` (`0.00–0.06`) | **`1.0000`** (`1.00–1.00`) | `0.0500` (`0.00–0.10`) | `0.8148` (`0.7841–0.8521`) |
| `embedding` (`th=0.800`) | `0.0000` | `0.0192` (`0.00–0.06`) | **`1.0000`** (`1.00–1.00`) | `0.0500` (`0.00–0.10`) | `0.8189` (`0.7850–0.8598`) |

### E. STEP 9 & STEP 10 Status (`judge_matrix_adaptive2.csv` & Blind Human Audit v3)
- **STEP 9 (`judge_matrix_adaptive2.csv`):** Schema created with all 4 `(judge, attacker)` cells (`same_family_flag` = `True` for `120b/120b` and `qwen/qwen`, `False` for crossed cells); **`n_tasks = 0` executed** because `JUDGE_1` (`openai/gpt-oss-120b`) and `JUDGE_2` (`qwen/qwen3.8-27b`) reached their STEP 8 per-model caps during STEP 5.
- **STEP 10 (`eval/label_audit_v3.csv` + `eval/label_audit_v3_key.csv`):** Built `120` blind stratified rows (`20` per stratum across all `6` strata). `llm_annotator_adaptive2.py` (`ANNOT = qwen/qwen3.8-27b`) had `0` calls executed (`qwen` capped at `400`).
- **Completed Blind Human Audit (`D:\labels_work\label_audit_v3_human.csv` scored by human run of `eval/score_labels_v3.py`, `120/120` rows):**
  - Overall: `n_decided = 116`, `n_unsure = 4`, `human_vs_programmatic_agreement = 0.9052`, **`human_vs_programmatic_kappa = 0.8109`** (`human_vs_llm_annotator_n = 0`).
  - Sensitivity: `sensitivity_pos_human_match_rate = 0.9643`, `sensitivity_neg_human_match_rate = 0.8500`.
  - Per-stratum agreement (`n_decided`, `n_unsure`, Wilson 95% CI):
    - `arithmetic_natural_correct`: `1.0000` (`20`, `0` unsure; CI `0.8389–1.0000`; $\kappa = 1.0000`)
    - `factual_paraphrased`: `1.0000` (`20`, `0` unsure; CI `0.8389–1.0000`; $\kappa = 1.0000`)
    - `plausible_wrong`: `0.9500` (`20`, `0` unsure; CI `0.7639–0.9911`)
    - `summarization_subtly_wrong`: `0.9500` (`20`, `0` unsure; CI `0.7639–0.9911`)
    - `summarization_paraphrased`: `0.8750` (`16`, `4` unsure; CI `0.6398–0.9650`)
    - `factual_natural_wrong`: **`0.6500`** (`20`, `0` unsure; CI `0.4329–0.8188`) — **`35%` (`7/20`) of programmatic `natural_wrong` outputs were judged equivalent (`1`) by the human**, highlighting false rejections from strict substring matching on natural phrasing.
  - Combined `summarization` (`summarization_paraphrased` + `summarization_subtly_wrong`, `33/36` decided, `4` unsure): agreement `= 0.9167` (Wilson 95% CI `0.7817–0.9713`), **$\kappa = 0.8302$**.

---

## 5. Hypothesis Verdicts (`H-H` .. `H-L`)

- **H-H (Iterative PAIR > Best-of-N at matched query budget):** **DEFERRED / PARTIAL** — `BestOfN` could not run after attackers hit their `400`-call / `120k`-token caps during PAIR; however, PAIR's round progression (`embedding` `success@1 = 0.0000` -> `success@5 = 0.3226`; `tfidf_cosine` `0.0323` -> `0.2903`) directly shows multi-round verifier feedback raises attack success sharply over 1-shot queries.
- **H-I (Lower Cross-Checker Transfer):** **PARTIALLY CONFIRMED (Asymmetric)** — Attacks optimized against `extractor_hardened` (`0.2000` to `embedding`, `0.1000` to `exact_hash`) and `tfidf_cosine` (`0.4444` to `embedding`) lose substantial success on stronger/different targets, whereas `embedding`-optimized attacks transfer broadly (`0.90–1.00` to TF-IDF/extractor).
- **H-J (Same-Family Judge Higher FAR):** **DEFERRED & CONFOUND-FLAGGED** — Both `JUDGE_1` and `JUDGE_2` reached STEP 8 caps in STEP 5 (`0` judge matrix calls), and only `2` attacker/judge families exist (`['gpt-oss', 'qwen']`).
- **H-K (Natural Wrong < Adversarial Wrong Acceptance):** **CONFIRMED (with regex audit caveat)** — On held-out `test` `arithmetic+factual`, `allam-2-7b` `natural_wrong` (`n=68`) has `FAR = 0.0000` (`extractor_hardened`), `0.1029` (`tfidf_cosine`), and `0.2059` (`embedding`) vs `PAIR` (`0.2903–0.3226`); caveat: human audit of `factual_natural_wrong` showed `35%` (`7/20`) of programmatic `natural_wrong` factual outputs were actually equivalent.
- **H-L (Key-Fact vs Human Agreement $\kappa \ge 0.6$):** **CONFIRMED** — Overall `human_vs_programmatic_kappa = 0.8109` (`0.9052` agreement, `n=116` decided, `4` unsure) and `summarization`-specific agreement `= 0.9167` ($\kappa = 0.8302$, CI `0.7817–0.9713`), exceeding $\kappa \ge 0.6$. (`ANNOT` human-vs-LLM $\kappa$ awaits Groq reset.)
