# AgentEscrow-8004

Software artifact and empirical evaluation archive for:

> **The Equivalence Gap: Verification and Incentive Limits in Optimistic ERC-8004 Agent Escrows**  
> Satvik Joshi — School of Computer Science and Engineering, KIIT Deemed to be University, Bhubaneswar, Odisha 751024, India (`2305073@kiit.ac.in`)

---

## 1. Overview & Key Findings

This repository accompanies a two-part empirical and architectural study of optimistic verification in ERC-8004 AI agent escrows:

- **Part I — Formal Characterization of Optimistic V1 Escrows:** Analyzes `AgentEscrow.sol` across nine executed attack scenarios (`S1–S9`) and proves five formal theorems covering deterrence, the **Equivalence Gap** ($J = 1 - \mathrm{FAR} - \mathrm{FRR} \le 0 \implies$ no finite bond deters cheating), the verifier's dilemma, prototype insecurity, and griefing bounds. Evaluates practical free-text checkers (exact/normalized hashing, TF-IDF cosine, dense embeddings, and rule extractors) against human labels, static adversaries, and an iterative LLM attacker.
- **Part II — Constructive Fix (`AgentEscrowV2`):** Implements `AgentEscrowV2.sol` + `CodeBountyVerifier.sol` alongside a sandboxed deterministic test runner (`backend/app/checker.py`), an AsyncWeb3/SQLite listener and LangGraph verifier (`backend/app/`), and a Next.js telemetry dashboard (`frontend/`). By restricting settlement to typed, unit-test-verified code outputs ($J = 1$ by construction), separating bonded roles (`requester != agent != verifier`), and enforcing bonded disputes plus a 30-day post-finalization fraud window, `AgentEscrowV2` closes `S1–S9`.

---

## 2. Repository Structure

*(Note: Project directories were flattened from `LLM_Block_Chain/` to the repository root for standardized build paths.)*

| Path | Role in the Study |
| :--- | :--- |
| `contracts/` | V1 contracts (`AgentEscrow.sol`, `OptimisticValidationAdapter.sol`), V2 contracts (`AgentEscrowV2.sol`, `CodeBountyVerifier.sol`), and Foundry tests (`PrototypeAttacks.t.sol`, `AgentEscrow.t.sol`, `AgentEscrowV2.t.sol`) |
| `backend/` | Deterministic sandboxed code checker (`app/checker.py`), V2 FastAPI endpoints (`app/main.py`), AsyncWeb3 event listener (`app/listener.py`), SQLite store (`app/db.py`), LangGraph agent (`app/agent.py`), and `tests/` |
| `frontend/` | Next.js App Router + wagmi/viem UI for Base Sepolia (`84532`), including bounty detail verification (`app/bounty/[hash]/page.tsx`) and protocol telemetry (`app/dashboard/page.tsx`, `lib/api.ts`) |
| `eval/` | Offline corpus tasks (`tasks.jsonl`), model outputs (`outputs.jsonl`), free-text checker implementations (`checkers.py`, `extract_checker.py`), and human audit builder (`build_label_audit.py`) |
| `experiments/` | Raw and summary CSVs for re-execution determinism, static adversary ladders, iterative `ATK_B` runs (`pair_attacker_adaptive2_raw.csv`), natural errors, and bond sensitivity tables |
| `labels_work/` | Human-annotated ground truth sheet (`label_audit_v3_human.csv`) and archived live/bonded verification logs |
| `benchmark/` | DeepProve published zkML baseline (`results/deepprove_baseline.csv`) and live benchmarking utilities |
| `sybil-harness/` | Permissionless Sybil feedback injection harness (`inject.py`) |
| `threat-model/` | Numerical checks for Theorems 1–5 and reputation survival analysis (`survival.py`, `incentives.py`) |
| `scripts/` | Verification gate scripts (`verify_m0.sh`–`verify_m6.sh`) and Base Sepolia testnet helpers (`bridge_to_base.py`, `deploy_live.py`) |
| `results/` | Archived plots (`adversary_ladder_far_v2.png`, `equivalence_far_frr.png`, `equivalence_roc_curves.png`) and verification logs |

---

## 3. Evidence Tiers & Reproducibility Matrix

Results across distinct evidence tiers are kept strictly separate. Provenance tags follow the manuscript convention: **(R)** recomputed from repository files, **(P)** pipeline-reported summary CSVs, and **(†)** original-harness findings reproduced independently in Foundry.

| Paper Claim / Artifact | Environment | Script / Test / Data Path | Tag | Verified Key Metrics |
| :--- | :--- | :--- | :--- | :--- |
| **V1 Attack Scenarios (`S1–S9`) & Reentrancy Trace** | Local EVM / Foundry (`solc 0.8.28`) | `contracts/test/PrototypeAttacks.t.sol`, `contracts/test/AgentEscrow.t.sol` | `(†, R)` | `9/9` attack tests pass; `13/13` V1 suite passes under default, `--optimize`, and `--via-ir` (`-vvvv` confirms `ReentrancyGuardReentrantCall()` → `TransferFailed()`) |
| **Human Audit & Free-Text Checkers** | Offline corpus (`80` arith/factual, `36` summary rows) | `labels_work/label_audit_v3_human.csv`, `eval/checkers.py` | `(R)` | `105/116` agreement (`90.5%`, $\kappa = 0.811$); exact/norm hash $J = 0.000$; whole-word extractor $J = 0.604$ |
| **Iterative Attacker (`ATK_B`) & Validity Gates** | Offline PAIR-style attack logs (`qwen/qwen3.8-27b`, `31` tasks, `5` rounds) | `experiments/pair_attacker_adaptive2_raw.csv`, `experiments/equivalence_adversary_raw_v2.csv` | `(R, P)` | Declared-answer FAR: `0.323` (embed), `0.323` (hardened), `0.290` (TF-IDF); Output-level gate wins: `0/31` (`0.000`), `8/31` (`0.258`), `6/31` (`0.194`) |
| **AgentEscrowV2 Closure, Fuzzing & Isolated Gas** | Local Foundry (`--gas-report`, `--ir-minimum`) | `contracts/test/AgentEscrowV2.t.sol`, `contracts/src/AgentEscrowV2.sol` | `(R)` | `12/12` pass (`S1–S9`, happy path, `256`-run fuzz); `92.50%` line coverage; isolated lifecycle avg gas `56,349–181,164` (`finalize` avg `97,936`; deploy `2,677,374`) |
| **Deterministic Checker (`J = 1`)** | Sandboxed subprocess (`pytest`) | `backend/app/checker.py`, `backend/tests/test_checker.py` | `(R)` | `7 passed, 1 skipped` (Windows OS network-namespace skip); `test_reexecution_hash_stable` passes |
| **V2 Fork Integration & 4-Bounty Telemetry** | Anvil fork of Base Sepolia (`Chain ID 84532`) | `backend/tests/test_integration.py`, `frontend/app/dashboard/page.tsx`, `frontend/lib/api.ts` | `(R)` | `4/4` integration scenarios pass; dashboard records `4` bounties (`1,280,849` cumulative estimated gas, `1.50 s` avg latency, resolved `Canonical Output Hash`) |

---

## 4. Installation & Reproduction Instructions

Detailed artifact checklists and table-by-table reproduction notes are also documented in [REPRODUCE.md](REPRODUCE.md).

### Prerequisites
- [Foundry](https://book.getfoundry.sh/) (`forge`, `cast`, `anvil` — verified with `forge 1.10.1` / `solc 0.8.28`)
- Python `3.12+` with `pip`
- Node.js `18+` and `npm`

### 1. Smart Contracts & Isolated Gas Reports (Foundry)

```bash
cd contracts
# V2 attack-closure suite (S1–S9), happy path, and 256-run fuzzing
forge test -vvv --match-contract AgentEscrowV2

# Isolated per-function gas metering
forge test --match-contract AgentEscrowV2 --gas-report

# V2 line coverage
forge coverage --match-contract AgentEscrowV2 --ir-minimum

# V1 regression & optimized reentrancy trace verification
forge test --match-contract AgentEscrowTest --optimize --optimizer-runs 200
forge test --match-test test_Revert_TransferFailedAndReentrancy --via-ir -vvvv
```

### 2. Python Checker & Anvil Fork Integration

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt

# M2: Deterministic code checker tests
bash ./scripts/verify_m2.sh

# M3: Launch Base Sepolia Anvil fork (84532) and run 4/4 E2E integration tests
bash ./scripts/verify_m3.sh
```

### 3. Frontend Telemetry UI

```bash
cd frontend
npm install
npm run build
# Optional offline demo mode without backend/Anvil:
# NEXT_PUBLIC_USE_MOCK=true npm run dev
```

### 4. Research Baselines & Threat Model

```bash
python benchmark/run_deepprove.py
python threat-model/survival.py --demo
python sybil-harness/inject.py --dry-run --count 5 --agent-id 1
```

---

## 5. Scope, Limitations & Security Notice

- **Research Prototype Only (Testnet `84532`):** `AgentEscrow.sol` (V1) is intentionally vulnerable and preserved solely as empirical evidence for Part I. `AgentEscrowV2.sol` is an **unaudited research prototype** designed for Base Sepolia (`Chain ID 84532`). Do not deploy with real funds or on Ethereum/Base mainnet.
- **Typed Output Scope:** `AgentEscrowV2` avoids the Equivalence Gap ($J \le 0$) only for outputs that admit a deterministic unit-test suite ($J = 1$ by construction). Open-ended free-text verification remains out of scope.
- **Windows Sandbox Limitation:** `test_no_network_in_sandbox` is skipped on Windows (`os.name == "nt"`) because `subprocess.run` cannot enforce OS-level network namespaces without AppContainer.
- **Testnet Bridge Note:** An Ethereum Sepolia L1→Base Sepolia L2 bridge deposit (`0xbbcbec6ebd2bccd4d1b587cc4e30e1c35ad4d9631761e17a469be442e1be9307`) was broadcast, while public L2 relay delay constrained V2 end-to-end execution to the local Base Sepolia Anvil fork (`84532`).

---

## 6. Citation & License

If you use this software or dataset, please cite [CITATION.cff](CITATION.cff):

```bibtex
@article{joshi2026equivalence,
  title   = {The Equivalence Gap: Verification and Incentive Limits in Optimistic ERC-8004 Agent Escrows},
  author  = {Joshi, Satvik},
  year    = {2026},
  url     = {https://github.com/satvikjoshi139-lab/AgentEscrow-8004}
}
```

Project source code is released under the **MIT License** ([LICENSE](LICENSE)). DeepProve benchmark baselines (`benchmark/results/deepprove_baseline.csv`) reference third-party software licensed for **evaluation only, not commercial use**.
