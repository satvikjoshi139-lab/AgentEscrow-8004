# AgentEscrow-8004: Verifiable AI Agent Escrow (V1 Prototype & V2 Code-Bounty Architecture)

Free-stack AI agent verification and escrow platform targeting **Base Sepolia (`Chain ID 84532`)**, containing:
- **V1 Prototype (`contracts/src/AgentEscrow.sol` + `OptimisticValidationAdapter.sol`)**: Original optimistic escrow analyzed across nine attack scenarios (`S1–S9`) and five formal theorems.
- **V2 Architecture (`contracts/src/AgentEscrowV2.sol` + `CodeBountyVerifier.sol`)**: Bonded code-bounty escrow restricting settlement to typed, unit-test-verified outputs ($J = 1$ by construction), enforcing role separation (`requester != agent != verifier`), bonded challenges, 30-day post-finalization fraud proofs, and `cancel()` recovery.
- **Deterministic Checker (`backend/app/checker.py`) & V2 Backend (`backend/app/{main,agent,listener,db}.py`)**: Sandboxed test runner with normalized `keccak256` transcript hashing, AsyncWeb3 event cursor persistence, and a LangGraph verifier flow.
- **Next.js Telemetry Frontend (`frontend/`)**: Base Sepolia (`84532`) UI with wagmi/viem, bounty detail verification view (displaying resolved `Canonical Output Hash` from `verdict_hash`/`patch_hash`), agent/verifier bond registry, and Anvil fork telemetry dashboard.

---

## Verified Test & Gas Metrics

- **V2 Contract Tests (`contracts/test/AgentEscrowV2.t.sol`)**: `12/12` passing (all 9 attack closures `S1–S9`, `test_happyPath`, `testSuiteHash`, and 256-run `testFuzz_rewardAndBond`), `92.50%` line coverage on `AgentEscrowV2.sol` (`--ir-minimum`).
- **Isolated V2 Per-Function Gas (`forge test --match-contract AgentEscrowV2 --gas-report`)**:
  - `AgentEscrowV2` deployment: `2,677,374` gas (`12,476` bytes); `CodeBountyVerifier` deployment: `293,013` gas (`1,137` bytes).
  - Lifecycle averages: `56,349` (`deliver`) – `181,164` (`createBounty`), with `claim` `72,962`, `submitVerdict` `155,994`, `finalize` `97,936`, `openDispute` `43,592`, `cancel` `69,545`, `registerVerifier` `65,977`, `submitFraudProof` `61,616`.
- **V1 Regression & Reentrancy Trace (`contracts/test/AgentEscrow.t.sol`)**: `13/13` passing under default, `--optimize --optimizer-runs 200`, and `--via-ir` (`test_Revert_TransferFailedAndReentrancy` trace confirms `ReentrancyGuardReentrantCall()` -> `TransferFailed()`).
- **Backend Checker & Fork Integration (`backend/tests/`)**: `7 passed, 1 skipped` (Windows network namespace skip) in `test_checker.py`, plus `4/4` passing end-to-end integration scenarios on a Base Sepolia Anvil fork (`84532`).

---

## Quick Start

```bash
cp .env.example .env
# Edit .env with your GROQ_API_KEY, testnet PRIVATE_KEY / LIVE_DEPLOYER_KEY, and contract addresses
docker compose up --build
```

Services started by `docker compose up --build`:
- `anvil`: Base Sepolia (`84532`) fork on `http://localhost:8545`
- `backend`: FastAPI + AsyncWeb3 listener on `http://localhost:8000` (`/health`, `/bounties-v2`, `/bounties-v2/{hash}`, `/ws/bounties-v2`)
- `frontend`: Next.js App Router UI on `http://localhost:3000`
- `sybil-harness`: Dry-run Sybil harness container
- `benchmark`: DeepProve baseline + threat-model survival demo container

For offline frontend development without the backend running, set `NEXT_PUBLIC_USE_MOCK=true` in `.env`.

---

## Running Verification Suites

1. **V2 & V1 Smart Contracts (Foundry)**:
   ```bash
   cd contracts
   forge test -vvv --match-contract AgentEscrowV2
   forge test --match-contract AgentEscrowV2 --gas-report
   forge test --match-contract AgentEscrowTest --optimize --optimizer-runs 200
   ```
2. **Deterministic Checker & Anvil Fork Integration (pytest)**:
   ```bash
   bash ./scripts/verify_m2.sh
   bash ./scripts/verify_m3.sh
   ```
3. **Frontend Production Build**:
   ```bash
   cd frontend && npm run build
   ```
4. **Research Artifacts (Sybil, DeepProve Baseline, Threat-Model Survival)**:
   ```bash
   python sybil-harness/inject.py --dry-run --count 5 --agent-id 1
   python benchmark/run_deepprove.py
   python threat-model/survival.py --demo
   ```

---

## Known Limitations

- **Non-bit-exact LLM re-execution:** Groq `temperature=0` + `seed` is **not** bit-exact across independent runs; V2 avoids this for code bounties via deterministic unit-test transcript hashing.
- **Testnet-only ERC-8004 registries & L2 relay:** Base Sepolia (`84532`) is used strictly with testnet funds.
- **Windows checker sandbox:** `test_no_network_in_sandbox` is skipped on Windows (`os.name == "nt"`) because `subprocess.run` lacks OS-level network namespaces without AppContainer.
- **DeepProve evaluation license:** DeepProve benchmark baselines (`benchmark/results/deepprove_baseline.csv`) reference third-party software licensed for **evaluation only, not commercial use**.

---

## License

Project source code is released under the **MIT License**. DeepProve benchmark baselines reference third-party software licensed for **evaluation only, not commercial use**.
