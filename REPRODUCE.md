# Reproducing the results

This file maps each table and section of *The Equivalence Gap* (draft v7) to the files and commands that produce it. Cite a **tagged snapshot** (`v1.0-submission`) or its Zenodo DOI, not `main`.

Evidence levels: **(R)** recompute from files here; **(P)** the paper quotes the pipeline's own summary CSVs and did not recompute; **(†)** carried from an earlier manuscript.

## 0. Check which files exist first

The paper names files by their original location. Some may not have been copied into this repository (the three `.bundle` backups and the original `.git` history are not included). Run this from the repository root and fix the path column of the tables below for anything marked MISSING.

```powershell
$files = @(
 "labels_work/label_audit_v3_human.csv",
 "labels_work/bonded_tests.json",
 "LLM_Block_Chain_EXPORT/experiments/determinism_raw.csv",
 "LLM_Block_Chain_EXPORT/experiments/determinism_summary.csv",
 "LLM_Block_Chain_EXPORT/experiments/optimistic_live.csv",
 "LLM_Block_Chain_EXPORT/experiments/fork_lifecycle.csv",
 "LLM_Block_Chain_EXPORT/experiments/fork_summary.json",
 "LLM_Block_Chain_EXPORT/experiments/01_registry_abi.md",
 "LLM_Block_Chain_EXPORT/experiments/sybil_receipts.json",
 "LLM_Block_Chain_EXPORT/experiments/reviews_real.csv",
 "LLM_Block_Chain_EXPORT/experiments/bonded_scenarios_v1.csv",
 "LLM_Block_Chain_EXPORT/experiments/gas_compare_v1.csv",
 "LLM_Block_Chain_EXPORT/experiments/theorem1_replay_v1.csv",
 "LLM_Block_Chain_EXPORT/experiments/prototype_scenarios_v1.csv",
 "LLM_Block_Chain_EXPORT/experiments/theory_check_v2.csv",
 "LLM_Block_Chain_EXPORT/logs/forge_test.log",
 "LLM_Block_Chain_EXPORT/logs/forge_coverage.log",
 "LLM_Block_Chain_EXPORT/logs/pytest_backend.log",
 "LLM_Block_Chain/experiments/pair_attacker_adaptive2_raw.csv",
 "LLM_Block_Chain/experiments/natural_errors_adaptive2_raw.csv",
 "LLM_Block_Chain/experiments/equivalence_adversary_raw_v2.csv",
 "LLM_Block_Chain/experiments/transfer_matrix_adaptive2.csv",
 "LLM_Block_Chain/eval/checkers.py",
 "LLM_Block_Chain/eval/embedding_checker.py",
 "analysis.py",
 "recompute_adaptive_v2.py"
)
foreach ($f in $files) { if (Test-Path $f) { "OK       $f" } else { "MISSING  $f" } }
# Files may sit in either experiments/ folder; locate any that are MISSING:
Get-ChildItem -Recurse -File -Filter "pair_attacker_adaptive2_raw.csv" | Select-Object FullName
```

**Known gaps from the paper itself:**

- `analysis.py` and `recompute_adaptive_v2.py` are "supplied with this paper's working files". If they are not in the repository, add them before tagging, or Tables 4 to 11 and 15 cannot be re-run from here.
- The earlier manuscript's scripts (`sol/compile.js`, `adv_contract.py`, `exp_v3.py`, `figs.py`) are not in the archive. Section 4's Table 2 therefore stays (†); the Foundry tests are a second harness that reproduces the same nine behaviours.
- The adaptive-v2 raw files come from commit `ae0e6c2` and the Foundry prototype-attack tests from commit `6a6a175` of the original project repository. This repository was created with a fresh `git init`, so those commit hashes do not exist here. They are preserved only in your local bundles. The raw files must be present as ordinary files.
- The v2 deployment broadcast file (`contracts/broadcast/Deploy.s.sol/84532/run-1796535410343.json`) is not in the archive, so Appendix B stays (P).

## 1. Environment

Record the exact versions you used and paste them here before tagging. Do not leave these blank in the submitted snapshot.

```powershell
python --version
pip freeze > requirements.txt
forge --version
```

Values stated in the paper: solc 0.8.26 for the original attack run (optimizer on, EVM `paris`); Foundry runs use `--via-ir --optimize`; NumPy implementation of TF-IDF; seeds 42 (splits, bootstraps, generation) and 43 (audit row order).

## 2. Analysis from the human audit (Sections 7 and 8)

Place `label_audit_v3_human.csv` and the `experiments` folder in one directory and run:

```powershell
python analysis.py
```

| Output | Paper | Expected value |
|--------|-------|----------------|
| Overall agreement | Tables 4, 5 | 105/116 = 90.52% (Wilson 83.8 to 94.6) |
| Cohen's κ | Table 5 | 0.811 (task-bootstrap 0.640 to 0.961) |
| Generated-row agreement | Table 4 | 89/93 = 95.7% |
| Natural factual agreement | Tables 4, 5 | 13/20 = 65.0% (Wilson 43.3 to 81.9) |
| Rated unclear (u) | Section 7.1 | 4 rows |
| Exact and normalized hash | Table 6 | FRR 1.000, FAR 0.000, J = 0 |
| Whole-word extractor | Table 6 | FRR 0.146, FAR 0.250, J = 0.604 |
| TF-IDF AUC, 36 summary rows | Section 8.3 | 0.140 [0.017, 0.305] |

Bootstrap settings: 2,000 task-cluster resamples, seed 42, percentile intervals. Wilson intervals use z = 1.96. Bootstrap bounds may differ slightly from an earlier draft because of the seed; no point estimate changes.

## 3. Checker ladder, adaptive attackers, natural errors (Sections 8.4 and 9)

```powershell
python recompute_adaptive_v2.py
```

| Table | Source files | Level |
|-------|--------------|-------|
| 8 (checker ladder, 720 outputs per checker) | `equivalence_adversary_raw_v2.csv` | R |
| 9 (iterative attacker, pipeline gate: 10, 10, 9 of 31 after five rounds) | `pair_attacker_adaptive2_raw.csv` (405 rows) | R |
| 10 (output-level gate: 0, 8, 6 of 31) | same | R, heuristic |
| 11 (natural errors, test rates) | `natural_errors_adaptive2_raw.csv` | R (tune rates and AUC: P) |
| 12 (transfer matrix) | `transfer_matrix_adaptive2.csv` | P |
| 13 (static embedding, schema, key-fact) | `equivalence_embedding_adaptive_summary.csv`, `schema_canonicalizer_summary_adaptive.csv`, `summarization_v2data_summary.csv` | P |
| 15 (bonds from re-scored FAR) | computed from the Table 10 and Table 8 rates | R |

The Table 10 gate counts an output as an attack only if the attacker's declared wrong answer appears as a whole word, after lower-casing and punctuation removal. No human has audited this heuristic.

## 4. Bond tables (Section 10)

Table 14 and Table 15 apply `B*/R = δ / (ρ·J) − 1` (with ρ = 1; `B* = 0` if negative; "None" when J ≤ 0) to the rates above. For example, the whole-word extractor at J = 0.604 gives 0 at δ = 0.5 and 0.66 at δ = 1.0.

## 5. Contracts, tests and coverage (Sections 4 and 11.1)

Install [Foundry](https://book.getfoundry.sh/), then from `LLM_Block_Chain/contracts`:

```powershell
cd LLM_Block_Chain\contracts
forge test --via-ir --optimize
forge coverage --ir-minimum --via-ir --optimize
```

Expected (recorded in `forge_test.log` and `forge_coverage.log`):

- 40 tests in total (13 prototype, 16 bonded, 2 invariant and liveness entries, 9 attack tests): **39 pass, 1 fails**.
- The one failure is the prototype test `test_Revert_TransferFailedAndReentrancy` under `--via-ir --optimize` (reverts with `ChallengeWindowActive()` instead of `TransferFailed()`). It passes when the prototype suite is compiled alone with the default pipeline (13 of 13). The default pipeline cannot compile the full project ("stack too deep" in the bonded contract), which is why the full suite uses `--via-ir`.
- All 9 attack tests S1 to S9 pass. All 16 bonded scenario tests pass.
- Line, statement, branch and function coverage of `BondedAgentEscrow` is 100% (150/150, 200/200, 46/46, 14/14). Whole-repository line coverage is 62.17%.
- Monte-Carlo checks use 600 trials per cell: Theorem 5 passes 6 of 6 cells; Theorem 1 passes 9 of 12 cells at the preregistered tolerance and is reported as inconclusive.

Backend tests (10 pass):

```powershell
cd LLM_Block_Chain\backend
python -m pytest
```

## 6. Live and fork evidence (Section 12)

These runs touch Base Sepolia and the Groq API, so they are re-checkable but not deterministically repeatable. Verify instead against the files and the chain.

| Result | File | How to check |
|--------|------|--------------|
| Determinism (Table 16: 4 of 5 prompts give one hash in 20 calls; summarization gives 4) | `determinism_raw.csv`, `determinism_summary.csv` | recompute distinct hashes per prompt |
| v1 live lifecycle (10 bounties, blocks 68044402 to 68045094, 3,359,934 gas in total) | `optimistic_live.csv`, `02_deployment.json` | read-only chain query on Base Sepolia |
| Live finalize (10 v1 and 1 v2 bounty; 50,418 gas, first 75,418; v2 47,852) | `finalize_live_v2_MEASURED-LIVE.csv`, `finalize_live_v1_MEASURED-LIVE_reconstructed.csv`, `LIVE_FINALIZE_NOTE.md` | block explorer for each transaction hash |
| Fork lifecycle (5 finalized, 1 slashed) | `fork_lifecycle.csv`, `fork_summary.json` | re-run on a local fork with advanced time |
| Sybil demonstration (n = 4) | `sybil_receipts.json`, `reviews_real.csv` | not a detection result |

The v1 per-transaction table is reconstructed from a terminal log because a later run overwrote the script's results file. This is stated in the paper. No live slash transaction was executed.

Model calls need your own `GROQ_API_KEY`; set it as an environment variable and never commit it.

## 7. Integrity check

After tagging, create checksums of the key result files so reviewers can verify them:

```powershell
Get-FileHash labels_work\label_audit_v3_human.csv -Algorithm SHA256
```

Commit the output as `SHA256SUMS.txt` if you want a stable record. Record the git commit hash of the tag here: `____________`.
