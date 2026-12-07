# Pre-Registration: Prototype Attack Baseline & `BondedAgentEscrow` Verification (`bonded-v1`)

**Date Registered:** 2026-12-07  
**Branch:** `bonded-v1` (created from `adversary-ladder` `BASE = d4fbfc614f87ef7eb8d49744f999322b29f5bf25`)  
**Dataset Label:** `MEASURED-LOCAL-EVM`  
**Status:** Pre-registered **prior** to writing or running any Forge tests.

---

## 1. Adjudication Rule (`BondedAgentEscrow.sol`)
- **Bounty Creation:** `id = keccak256(abi.encodePacked(msg.sender, promptHash, schemaHash, salt))`, preventing front-running by unrelated callers. Validates `1 <= validators.length <= 15`, unique addresses, `agent` excluded from `validators[]`, `1 <= quorum <= validators.length`, `1 <= threshold <= 100`, `reward = msg.value > 0`. Sets `submitDeadline = block.timestamp + submitWindow`.
- **Work Submission:** Only designated `agent`, once, `block.timestamp <= submitDeadline`, with `msg.value >= minBond`. Records `B = msg.value` and `challengeEnd = block.timestamp + challengeWindow`.
- **Challenge:** Any address except `agent`, once, `block.timestamp <= challengeEnd`, with `msg.value >= minChallengeBond`. Records `B_c = msg.value` and `resolutionDeadline = challengeEnd + attestWindow`.
- **Validator Attestations:** Only addresses in `validators[]` (never `agent` or `challenger`), at most once per validator, only when challenged and `block.timestamp <= resolutionDeadline`, `score in [0, 100]`.
- **Finalization (`finalize(id)`):**
  - **Unchallenged (`block.timestamp > challengeEnd`):** Credits `R + B` to `agent`.
  - **Challenged (`block.timestamp > resolutionDeadline`):**
    - If `attestations.length >= Q`, bounded insertion sort over `<= 15` scores selects **lower median** `m = scores[(n - 1) / 2]`:
      - `m >= T` (challenge fails): credits `R + B + B_c` to `agent`.
      - `m < T` (challenge succeeds): credits `R` to `requester`, `floor(B * alpha / 10_000) + B_c` to `challenger`, and remainder `B - floor(B * alpha / 10_000)` to immutable `treasury`.
    - If `attestations.length < Q` (insufficient quorum -> no-fault): credits `R` to `requester`, `B` to `agent`, `B_c` to `challenger`.
- **Unverified Reclaim (`reclaimUnverified(id)`):** `requester` only, if `submitWork` never occurred and `block.timestamp > submitDeadline`, credits `R` to `requester`.
- **Pull Settlement:** `finalize()` and `reclaimUnverified()` credit internal `credits[addr]`; `withdraw()` (`nonReentrant`) zeroes `credits[msg.sender]` before sending ETH so a reverting recipient cannot block settlement. No `slash()` exists.

---

## 2. Pre-Registered Scenarios

### A. Prototype Baseline (`contracts/test/PrototypeAttacks.t.sol` vs existing `AgentEscrow`)
| ID | Scenario | Expected Outcome on Existing `AgentEscrow.sol` |
|---|---|---|
| `S1` | Verifier submits `score=0`, window expires, `finalize()` runs | **VULNERABLE (`Finalized` emitted):** pays full `R` to agent despite `score=0` |
| `S2` | Arbitrary EOA submits `score=100`, `responseHash=0` | **VULNERABLE (`VerificationSubmitted` succeeds):** unauthenticated EOA verifies bounty |
| `S3` | Agent itself calls `submitVerification(..., 100, ...)` | **VULNERABLE (`VerificationSubmitted` succeeds):** self-attestation accepted |
| `S4` | Unrelated address calls `slash()` on honestly verified bounty | **VULNERABLE (`Slashed` emitted):** arbitrary third party grief-slashes honest work |
| `S5` | Attacker calls `submitVerification` first; honest verifier calls second | **VULNERABLE:** honest verifier reverts with `AlreadyVerified()` (single-writer DoS) |
| `S6` | Attacker front-runs `createBounty` with identical `requestHash` | **VULNERABLE:** requester's `createBounty` reverts with `BountyAlreadyExists()` |
| `S7` | Challenger calls `slash()` after `challengeDeadline` (`+1s`) | **VULNERABLE:** reverts `ChallengeWindowClosed()`, leaving bounty payable to agent |
| `S8` | No verification submitted; after window `finalize()` & `slash()` called | **VULNERABLE:** `finalize` reverts `NotVerified`, `slash` reverts `ChallengeWindowClosed` -> funds stranded forever |
| `S9` | Requester calls `slash()` after receiving work off-chain | **VULNERABLE (`Slashed` emitted):** requester reclaims `R` despite valid delivery |

### B. Bonded Scenarios (`contracts/test/BondedAgent.t.sol` vs `BondedAgentEscrow.sol`)
| ID | Scenario | Expected Outcome on `BondedAgentEscrow.sol` |
|---|---|---|
| `B-S1` | Challenger challenges bad work; validators attest `score=0 < T` | **CLOSED:** challenge succeeds; requester credited `R`, challenger `alpha*B + B_c`, treasury `(1-alpha)*B` |
| `B-S2` | Arbitrary EOA tries `attest()` | **CLOSED:** reverts `NotValidator` |
| `B-S3` | Agent tries `attest()` or `challenge()` | **CLOSED:** reverts (`NotValidator` / `AgentCannotChallenge`, and `agent` rejected in `validators[]`) |
| `B-S4` | Unrelated address challenges valid work; validators attest `>= T` | **CLOSED:** challenge fails; challenger forfeits `B_c` to `agent` (`R + B + B_c` credited to agent) |
| `B-S5` | Attacker calls `attest()` first; honest validators attest afterwards | **CLOSED:** no single-writer lock; attacker reverts `NotValidator` (or can't block quorum of honest validators) |
| `B-S6` | Attacker front-runs `createBounty` with same `(promptHash, schemaHash, salt)` | **CLOSED:** `id` binds `msg.sender`; requester's `id` differs and succeeds |
| `B-S7` | Challenge submitted at last allowed second (`block.timestamp == challengeEnd`) | **CLOSED:** challenge succeeds and opens `attestWindow` up to `challengeEnd + attestWindow` |
| `B-S8` | Agent never submits work; after `submitDeadline`, `reclaimUnverified()` runs | **CLOSED:** requester recovers `R` via pull credit (no stranded funds) |
| `B-S9` | Requester challenges valid work (`score >= T`) | **CLOSED:** requester loses `B_c` to `agent`; no unilateral requester `slash()` |
| `B-S10` | Griefing challenger disputes valid work with `minChallengeBond` (`score >= T`) | **CLOSED:** griefer loses `B_c` to `agent` |
| `B-S11` | Colluding rogue attestor (`Q >= 2`): rogue `100` vs two `0`s (`Q=3`), and rogue `0` vs two `100`s (`Q=3`) | **CLOSED:** lower median (`0 < T` and `100 >= T`) decides truthfully despite rogue |
| `B-Edge` | `attest` after `resolutionDeadline` reverts; reverting receiver does not block other settlements; duplicate/`>15` validators revert; 60s & 86400s variants (happy, challenge-success, no-fault) | All revert/settle exactly per spec |

---

## 3. Stateful Invariants (`contracts/test/BondedInvariant.t.sol`)
- **I1 (Exact Balance Conservation):** `address(escrow).balance == sum(unsettled_R + unsettled_B + unsettled_Bc) + sum(unwithdrawn_credits)` across every sequence of honest and malicious calls.
- **I2 (Single Settlement):** Every created bounty settles at most once (`settled_count[id] <= 1`); re-calling `finalize` or `reclaimUnverified` reverts.
- **I3 (Withdraw Upper Bound):** `totalWithdrawn <= totalDeposited` at every step.
- **I4 (Bounded Liveness & Zero Dust):** After advancing time past all windows (`submitDeadline + challengeWindow + attestWindow + 1`), every unsettled bounty can be settled via `finalize` or `reclaimUnverified`, and once every actor withdraws its `credits`, `address(escrow).balance == 0`.

---

## 4. Empirical Theorem Verification Design (`contracts/test/BondedTheorem.t.sol`, `NEEDS HUMAN REVIEW`)
- **Simulation Protocol:** On-chain Foundry `BondedAgentEscrow` execution (`gas price g_tx = 0`, explicit protocol-level gas constant `g = 0` or stated `g` in Theorem 5 formula as documented), `2,000` deterministic keccak-seeded trials per parameter cell, validator false-rejection probability `r` (`Bps`), detection probability `p = rho * (1 - f)`. All payoffs scaled in `1e18` (1 `ether` = `1.0` reward unit `R`).
- **(a) Theorem 5 (Anti-Griefing Challenger Bond):** Theoretical threshold `B_c* = (r * alpha * B - g) / (1 - r)` (with `g = 0` simulated on-chain). For parameter grid `(r in {0.05, 0.15}, alpha in {0.5, 1.0}, B in {0.5R, 1.0R})`:
  - Test `minChallengeBond = 0.50 * B_c*` (expected **positive** mean griefer payoff `E[U_grief] > 0`) and `minChallengeBond = 1.50 * B_c*` (expected **negative** mean griefer payoff `E[U_grief] < 0`).
  - **Acceptance Criterion:** At $\pm 50\%$ distance from `B_c*` (`N = 2,000` trials, worst-case binomial `SE <= 0.011 * (alpha*B + B_c)`), empirical mean sign matches theory (`> 0` below, `< 0` above) with `0` sign-flip mismatches across all tested cells; theoretical `E[U_grief]` matches empirical mean within `3.5 * SE` (`<= 0.05 R` tolerance).
- **(b) Theorem 1 / Bonded Deterrence (`experiments/bond_table_v2.csv`):** Using observed `arithmetic+factual` `tfidf_cosine` rows from `experiments/bond_table_v2.csv` (`rho = 1.0`, `clearly`: `FRR_p=0.125, FAR=0.0833 -> J=0.7917, B*/R=0.2631` at `delta=1.0`; `subtly`: `FAR=0.3083 -> J=0.5667, B*/R=0.7646` at `delta=1.0`; `plausible`: `FAR=0.575 -> J=0.3000, B*/R=0.6667` at `delta=0.5` and `B*/R=2.3333` at `delta=1.0`):
  - Note: in `BondedAgentEscrow`, a dishonest submission caught on challenge forfeits `B` and receives `0` reward (losing `k_c` -> net cheating payoff `U_cheat = (1 - p)*R - p*B - k_c` vs honest payoff `U_honest = (1 - r)*(R) - r*B - k_H` with honest false-reject `r = FRR_paraphrased` and detection `p = 1 - FAR`, so Theorem 4 bound `B* = max(0, delta/(rho*J) - 1)*R` governs `E[U_cheat] - E[U_honest]`).
  - Test `B = 0.50 * B*` (cheating advantage `E[U_cheat - U_honest] > 0`) and `B = 1.50 * B*` (cheating deterred `E[U_cheat - U_honest] < 0`), plus `B = 0` prototype baseline (`E[U_cheat - U_honest] > 0`).
  - **Acceptance Criterion:** Empirical mean `E[U_cheat - U_honest]` matches closed-form `((1 - FAR) - FRR_p)*(R + B)` margin sign (`> 0` at `0.5*B*` when `B*>0`, `< 0` at `1.5*B*`) within `0.05 R` (`3.5 * SE` at `N = 2,000`), `0` unexplained sign-flip errors.
