# AgentEscrow-8004

Authoritative software artifact and empirical reproducibility archive for:

> **The Equivalence Gap: Verification and Incentive Limits in Optimistic ERC-8004 Agent Escrows**  
> **Authors:** Satvik Joshi (`2305073@kiit.ac.in`), Arup Sarkar (`arup.sarkarfcs@kiit.ac.in`)  
> School of Computer Science and Engineering, KIIT Deemed to be University, Bhubaneswar, Odisha 751024, India

---

## 1. Project Overview & Evidence Provenance Tiers

This repository supports **ScienceDirect (Elsevier)** peer review with end-to-end smart contract code, Foundry test/gas suites, sandboxed off-chain verification software, archived human-label and adversary-ladder datasets, and live Base Sepolia (`Chain ID 84532`) settlement records.

1. **Part I — Formal Characterization of Optimistic V1 Escrows:** Demonstrates nine executed attack scenarios (`S1–S9`) against the V1 prototype (`AgentEscrow.sol`) and proves five formal theorems covering deterrence, the **Equivalence Gap** ($J = 1 - \mathrm{FAR} - \mathrm{FRR} \le 0 \implies$ no finite bond deters cheating), the verifier's dilemma, prototype insecurity, and griefing bounds. Evaluates practical free-text checkers (exact/normalized hashing, TF-IDF cosine, `bge-small` embeddings, and rule extractors) against human labels (`120` rows), static adversaries (`720` test outputs/checker), and a PAIR-style iterative LLM attacker (`ATK_B`, `31` tasks).
2. **Part II — Constructive Fix (`AgentEscrowV2` & `CodeBountyVerifier`):** Restricts settlement to typed, executable code outputs verified by a deterministic unit-test runner ($J = 1$ by construction), enforces constructor-configured bonds (`_minBondV`, `_minBondA`, `_minBondR`, `_minBondC`), separates the bonded verifier from requester and agent addresses, gates result recording via `onlyAuthorizedRunner` + `ResultNotRecorded`, adds failure/dispute fund release (`refundDisputedOrFailed()`), and includes a 30-day post-finalization fraud-proof window.

### Separated Evidence Tiers

Empirical evidence across distinct execution environments is never pooled and is tagged identically to the manuscript:

| Tag | Meaning |
| :--- | :--- |
| **`(R)`** | Directly recomputed from archived scripts, contracts, Foundry reports, or CSV/JSON files in this repository |
| **`(P)`** | Pipeline-reported summary metrics preserved in archived CSVs without re-calling external LLM APIs |
| **`(†)`** | Original-harness py-evm attack findings (`S1–S9`) independently reproduced in the local Foundry suite |

---

## 2. Paper-to-Artifact Traceability Map (Tables, Theorems & Live Proofs)

Every claim, theorem, table, figure, and transaction hash reported in the manuscript maps 1-to-1 to the repository files below:

| Paper Reference | Verified Key Claims / Metrics | Provenance | Exact Repository File(s) |
| :--- | :--- | :--- | :--- |
| **Section II Baselines** | DeepProve throughput (`174 tok/min` GPT-2, `86 tok/min` Gemma 3, `1,855 tok/min` distributed); LLM determinism (`100` live calls, `0.55` summary hash mismatch rate) | `(R, P)` | [`benchmark/results/deepprove_baseline.csv`](benchmark/results/deepprove_baseline.csv), [`benchmark/run_deepprove.py`](benchmark/run_deepprove.py), [`experiments/determinism_summary.csv`](experiments/determinism_summary.csv), [`experiments/determinism_raw.csv`](experiments/determinism_raw.csv), [`experiments/determinism.py`](experiments/determinism.py) |
| **Theorems 1 & 5** | `200,000`-draw randomized deterrence equivalence check (`0` mismatches) and `200,000`-draw griefing bound check (`0` mismatches) | `(R)` | [`eval/bond_table.py`](eval/bond_table.py), [`eval/theory_check.py`](eval/theory_check.py), [`experiments/theory_check_v2.csv`](experiments/theory_check_v2.csv), [`results/theory_notes.md`](results/theory_notes.md) |
| **Table I, Theorem 4 & Section III-D** | V1 attack scenarios `S1–S9` (`196,983–598,763` gas); `13/13` V1 Foundry tests passing across default, `--optimize`, and `--via-ir` (`ReentrancyGuardReentrantCall()` → `TransferFailed()`: `1,647,669` / `1,975,850` gas) | `(†, R)` | [`contracts/src/AgentEscrow.sol`](contracts/src/AgentEscrow.sol), [`contracts/src/OptimisticValidationAdapter.sol`](contracts/src/OptimisticValidationAdapter.sol), [`contracts/test/PrototypeAttacks.t.sol`](contracts/test/PrototypeAttacks.t.sol), [`contracts/test/AgentEscrow.t.sol`](contracts/test/AgentEscrow.t.sol), [`experiments/prototype_scenarios_v1.csv`](experiments/prototype_scenarios_v1.csv) |
| **Tables III–VI & Figs. 3–4** | Human audit (`120` rows, `105/116` agreement, $\kappa = 0.811$; exact/norm hash $J = 0.000$, whole-word extractor $J = 0.604$); static ladder (`720` outputs/checker); iterative `ATK_B` (`31` tasks, `5` rounds, output-level wins `0/31`, `8/31`, `6/31`); required bond multiples $B^*/R$ | `(R, P)` | [`labels_work/label_audit_v3_human.csv`](labels_work/label_audit_v3_human.csv), [`eval/checkers.py`](eval/checkers.py), [`eval/extract_checker.py`](eval/extract_checker.py), [`experiments/paper_tables_v2.csv`](experiments/paper_tables_v2.csv), [`experiments/equivalence_adversary_raw_v2.csv`](experiments/equivalence_adversary_raw_v2.csv), [`experiments/pair_attacker_adaptive2_raw.csv`](experiments/pair_attacker_adaptive2_raw.csv), [`experiments/ADAPTIVE2_LOG.md`](experiments/ADAPTIVE2_LOG.md), [`experiments/bond_table_v2.csv`](experiments/bond_table_v2.csv), [`results/adversary_ladder_far_v2.png`](results/adversary_ladder_far_v2.png), [`results/equivalence_far_frr.png`](results/equivalence_far_frr.png), [`results/equivalence_roc_curves.png`](results/equivalence_roc_curves.png) |
| **Table II, Section IV & Proposition 1** | Constructor-configured bonds (`_minBondV/A/R/C`), `onlyAuthorizedRunner`, `ResultNotRecorded`, `refundDisputedOrFailed()`, and 30-day `submitFraudProof` window | `(R)` | [`contracts/src/AgentEscrowV2.sol`](contracts/src/AgentEscrowV2.sol), [`contracts/src/CodeBountyVerifier.sol`](contracts/src/CodeBountyVerifier.sol) |
| **Tables VII–VIII & Section VI-B1/B2** | `16/16` Foundry `AgentEscrowV2Test` entries passing (including `256` fuzz runs); deploy `2,920,708` gas / `13,959` bytes (`AgentEscrowV2`) & `602,337` gas / `2,622` bytes (`CodeBountyVerifier`); isolated avg lifecycle gas `56,459–181,171` (`createBounty` `181,171`, `finalize` `97,936`, `refundDisputedOrFailed` `69,692`) | `(R)` | [`contracts/src/AgentEscrowV2.sol`](contracts/src/AgentEscrowV2.sol), [`contracts/src/CodeBountyVerifier.sol`](contracts/src/CodeBountyVerifier.sol), [`contracts/test/AgentEscrowV2.t.sol`](contracts/test/AgentEscrowV2.t.sol) |
| **Section VI-B3/B4, Fig. 5 & Live Base Sepolia Proofs** | `4/4` Anvil fork integration tests; `4`-bounty telemetry dashboard (`1,280,849` cumulative estimated gas, `1.50 s` nominal latency); live Base Sepolia (`Chain ID 84532`, `0.0005 ETH` bonds, `0.0001 ETH` reward): `CodeBountyVerifier` `0xF3A2E09da7de6865Ff0dfB33BA3D16e1FA9B26E4`, `AgentEscrowV2` `0xE34bbfe36A75c7D590FeCD8be77432d09D4d62bD`, honest `finalize` tx `0xfcb24495...7002ac796` (block `75585632`, `93,120` gas), fraud `openDispute` slash tx `0x7d951ee4...b84b0b0e7` | `(R)` | [`report/figures/live_deployment.txt`](report/figures/live_deployment.txt), [`scripts/deploy_live.py`](scripts/deploy_live.py), [`backend/app/checker.py`](backend/app/checker.py), [`backend/tests/test_checker.py`](backend/tests/test_checker.py), [`backend/tests/test_integration.py`](backend/tests/test_integration.py), [`backend/app/listener.py`](backend/app/listener.py), [`backend/app/agent.py`](backend/app/agent.py), [`backend/app/main.py`](backend/app/main.py), [`backend/app/db.py`](backend/app/db.py), [`frontend/app/dashboard/page.tsx`](frontend/app/dashboard/page.tsx), [`frontend/app/bounty/[hash]/page.tsx`](frontend/app/bounty/[hash]/page.tsx), [`frontend/lib/api.ts`](frontend/lib/api.ts) |
| **Archived V1 Live Logs & Registry Audit** | Preflight registry inspection, V1 Base Sepolia `v1`/`v2` finalize records, Sybil feedback receipts, and original forge/pytest logs | `(R, P)` | [`LLM_Block_Chain_EXPORT/experiments/optimistic_live.csv`](LLM_Block_Chain_EXPORT/experiments/optimistic_live.csv), [`LLM_Block_Chain_EXPORT/experiments/sybil_receipts.json`](LLM_Block_Chain_EXPORT/experiments/sybil_receipts.json), [`LLM_Block_Chain_EXPORT/logs/forge_test.log`](LLM_Block_Chain_EXPORT/logs/forge_test.log) |

---

## 3. Repository Structure

| Directory | Contents |
| :--- | :--- |
| `contracts/` | Solidity contracts (`AgentEscrow.sol`, `AgentEscrowV2.sol`, `CodeBountyVerifier.sol`, `OptimisticValidationAdapter.sol`) and Foundry test suites |
| `backend/` | Sandboxed code runner (`app/checker.py`), FastAPI service (`app/main.py`), AsyncWeb3 listener (`app/listener.py`), LangGraph verifier (`app/agent.py`), SQLite store (`app/db.py`), and `tests/` |
| `frontend/` | Next.js App Router + wagmi/viem UI targeting Base Sepolia (`84532`) |
| `eval/` | Offline corpus (`tasks.jsonl`, `outputs.jsonl`), free-text checkers (`checkers.py`, `extract_checker.py`), guard/theory verification scripts (`guard_tables.py`, `bond_table.py`, `theory_check.py`) |
| `experiments/` | Raw & summary CSVs for determinism, static adversary ladders, `ATK_B` PAIR rounds, natural errors, V1 scenarios, and bond tables |
| `labels_work/` | Single-rater human ground-truth sheet (`label_audit_v3_human.csv`) and reconstructed live finalize records |
| `benchmark/` | DeepProve published zkML throughput baseline (`results/deepprove_baseline.csv`) and measurement helpers |
| `threat-model/` | Incentive sensitivity & reputation survival modeling (`incentives.py`, `survival.py`) |
| `report/figures/` | Verified live Base Sepolia deployment & transaction log (`live_deployment.txt`) |
| `scripts/` | Base Sepolia testnet deployment (`deploy_live.py`, `bridge_to_base.py`) and milestone verification scripts (`verify_m0.sh`–`verify_m6.sh`) |
| `LLM_Block_Chain_EXPORT/` | Preserved pre-flatten experimental raw CSVs, broadcast JSONs, and test logs |

---

## 4. Step-by-Step Reviewer Reproduction Instructions

### Prerequisites

- **Foundry:** `forge`, `cast`, `anvil` (`solc 0.8.28`, tested with `forge 1.10.1`) — https://book.getfoundry.sh/
- **Python:** `3.12+` with `pip`
- **Node.js:** `18+` with `npm` (for optional frontend inspection)

### Step 1: Smart Contracts, Tests & Isolated Gas Reports (`Table I`, `Tables VII–VIII`, `Proposition 1`)

```bash
cd contracts

# Compile all contracts and test suites cleanly
forge build --via-ir

# V1 prototype attack scenarios (S1–S9) & 13-test V1 regression suite
forge test -vvv --match-contract AgentEscrow
forge test --match-contract AgentEscrowTest --optimize --optimizer-runs 200
forge test --match-test test_Revert_TransferFailedAndReentrancy --via-ir -vvvv

# V2 attack-closure suite (16 passing entries incl. S1–S9, access-control/refund tests, and 256 fuzz runs)
forge test -vvv --match-contract AgentEscrowV2

# Isolated per-function gas metering & deployment size (Table VIII)
forge test --match-contract AgentEscrowV2 --gas-report
```

### Step 2: Offline Python Metric, Table & Theorem Recomputation (`(R)` Claims)

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS:        source .venv/bin/activate
pip install -r backend/requirements.txt numpy scipy scikit-learn pytest

# Verify paper_tables_v2.csv schema invariants (no pooled FRR; binary AUCs are NaN)
python eval/guard_tables.py

# Recompute Theorems 1 & 5 200,000-draw algebraic verification checks (0 mismatches expected)
python -c "import eval.bond_table as bt, eval.theory_check as tc; print('Thm1 mismatches:', bt.run_200k_payoff_check()); print('Thm5 mismatches:', tc.verify_theorem_5())"

# Deterministic sandboxed code checker tests (7 passed; network isolation test skipped on Windows)
python -m pytest backend/tests/test_checker.py -v
```

### Step 3: Base Sepolia Anvil Fork Integration (`4/4` Scenarios)

Start a local Base Sepolia fork (`Chain ID 84532`) in one terminal, then run the V2 integration suite:

```bash
anvil --fork-url https://sepolia.base.org --chain-id 84532 --port 8545
python -m pytest backend/tests/test_integration.py -v
```

### Step 4: Inspecting Live Base Sepolia V2 Settlement Transactions

All BaseScan transaction hashes for the public Base Sepolia (`84532`) run—deploying `CodeBountyVerifier` and `AgentEscrowV2` with `0.0005 ETH` minimum bonds, registering a verifier, recording `passed=True` + post-window `finalize` (`0xfcb24495...7002ac796`), and executing `openDispute` slashing (`0x7d951ee4...b84b0b0e7`)—are recorded in [`report/figures/live_deployment.txt`](report/figures/live_deployment.txt) and reproducible with [`scripts/deploy_live.py`](scripts/deploy_live.py) using a funded `LIVE_DEPLOYER_KEY`.

---

## 5. Scope, Limitations & Security Notice

- **Research Artifact Only (`Chain ID 84532`):** `AgentEscrow.sol` (V1) is intentionally vulnerable and preserved solely as empirical evidence for Part I. `AgentEscrowV2.sol` is an **unaudited research prototype** evaluated on Foundry, Anvil, and Base Sepolia (`84532`). Do not deploy with real mainnet assets.
- **Typed Output Scope:** `AgentEscrowV2` avoids the Equivalence Gap ($J \le 0$) only when correctness is decided by a deterministic unit-test suite ($J = 1$ by construction) and recorded faithfully by an authorized runner (`onlyAuthorizedRunner`). As documented in Proposition 1 Scope, `refundDisputedOrFailed()` checks `lastPassed` and `disputed` without querying `CodeBountyVerifier`.
- **Windows Checker Note:** `test_no_network_in_sandbox` is skipped on Windows (`os.name == "nt"`), where Python `subprocess.run` cannot create OS network namespaces.

---

## 6. Citation & License

Cite [`CITATION.cff`](CITATION.cff) when referencing this artifact or manuscript. Source code is released under the **MIT License** ([`LICENSE`](LICENSE)). External zkML baseline figures ([`benchmark/results/deepprove_baseline.csv`](benchmark/results/deepprove_baseline.csv)) carry upstream evaluation-only license terms.
