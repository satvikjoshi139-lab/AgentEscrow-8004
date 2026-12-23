# Threat & Incentive Model — ERC-8004 Optimistic AI Agent Verification

**Contract Baseline:** `AgentEscrow` v2 (`0x71777bdB1F16BF8173Ae6A32ec9915ffF830D080`), `OptimisticValidationAdapter` (`0x4d733bA52d5cEc3014591c5dB5B25F4E0970F0a9`), Base Sepolia `ValidationRegistry` (`0x8004C269D0A5647E51E121FeB226200ECE932d55`), and `ReputationRegistry` (`0x8004B663056A597Dffe9eCcC1965A193B7388713`).

---

## 1. Actors, System Assumptions & Security Goals

### 1.1 Actors & Prototype Mapping
1. **Requester (`bounty.requester`):** Deposits reward $R$ (`msg.value > 0`) via `AgentEscrow.createBounty(requestHash, agent)` along with a 32-byte `requestHash` commitment to the prompt/task specification.
2. **Agent (`bounty.agent`):** Executes LLM inference off-chain and expects payout $R$ upon settlement (`finalize(requestHash)`).
3. **Verifier (`msg.sender` on `submitVerification`):** In the current repository (`backend/app/listener.py` + `agent.py`), an automated listener re-executes inference via Groq (`temperature=0`, `seed=42`) and calls `AgentEscrow.submitVerification(requestHash, score, responseURI, responseHash, tag)`. Notice `submitVerification` is **permissionless** on-chain (any EOA can submit once before `bounty.verified == true`).
4. **Challenger (`msg.sender` on `slash`):** Any watcher or requester who observes an invalid verification within the 24 h challenge window (`CHALLENGE_WINDOW = 24 hours = 86400s`) and calls `AgentEscrow.slash(requestHash)`. Notice `slash` is **permissionless** on-chain during `[t_create, challengeDeadline]` and refunds `reward` to `bounty.requester`.

### 1.2 Operational & Cryptographic Assumptions
- **Observability:** The challenger and verifier observe `BountyCreated` and `VerificationSubmitted` events (`requestHash`, `score`, `responseURI`, `responseHash`, `tag`) plus `ValidationRegistry.getValidationStatus(requestHash)`. Whether the full prompt plaintext and agent output artifact are public (`responseURI`) vs off-chain (`backend/app/db.py` `platform.db`) determines whether third-party challengers can independently re-run verification (`p > 0`).
- **24 h Dispute Window (`CHALLENGE_WINDOW = 86400s`):** Enforced by `block.timestamp > bounty.challengeDeadline` (`finalize`) and `block.timestamp <= bounty.challengeDeadline` (`slash`). Assumes Base Sepolia / rollup block timestamps cannot be manipulated by $> 24\text{ h}$ and censorship resistance ensures at least one honest challenger tx lands within $86400\text{ s}$.
- **Current Prototype vs. Target Bonded Protocol:** `AgentEscrow.sol` (both v1 and v2) locks **only requester reward $R$** — there is currently **no agent/verifier bond $B$** held in escrow and **no challenger reward share $\alpha B$** paid to `msg.sender` of `slash()`. Section 3 models the bonded optimistic mechanism ($B > 0$) while setting $B = 0$ reproduces the exact boundary behavior of the deployed prototype.

### 1.3 Security Goals
- **Safety:** An incorrect, fabricated, substituted, or uncommitted output must **never** finalize and pay reward $R$ to `bounty.agent`.
- **Liveness:** An honest execution submitted within the window must finalize and pay $R$ after $24\text{ h}$ (`CHALLENGE_WINDOW`), without indefinite censorship or zero-cost griefing (`slash`) by malicious challengers.

---

## 2. Attack Enumeration & Current Prototype Coverage

| # | Attack | Threat Mechanism | Stopped by Current Prototype? | Exact Prototype Coverage & Gap |
|---|---|---|---|---|
| 1 | **Empty or Random Output** | Agent/verifier returns empty string, truncated text, or random garbage to claim $R$. | **Partial (empty/error only)** | `agent.py` returns `score=0` if `output_hash == ""` or inference errors (`inference-error`). However, on-chain `AgentEscrow.submitVerification` accepts **any** `score` (even `0`!) and sets `bounty.verified = true`, allowing `finalize` after 24 h unless `slash()` is called or off-chain callers inspect `score >= 50` (`OptimisticValidationAdapter.MIN_TRUST_SCORE = 50`). Random non-empty text gets `score=100` whenever `expected_output_hash` is `None` (`strict=False`). |
| 2 | **Cached or Replayed Output** | Reusing a `requestHash` across bounties, or copying an old `responseHash` from another prompt. | **Partial (`requestHash` uniqueness only)** | `AgentEscrow.createBounty` reverts with `BountyAlreadyExists` on duplicate `requestHash`, and `submitVerification` reverts with `AlreadyVerified` once verified. However, `AgentEscrow.sol` does **not** bind `responseHash` to the prompt payload on-chain, so replaying an unrelated `responseHash` with `strict=False` is not blocked unless a challenger calls `slash()`. |
| 3 | **Cheaper-Model Substitution** | Agent runs a weak/tiny model instead of the contracted `GROQ_MODEL` (`openai/gpt-oss-20b`), pocketing cost delta $\Delta k$. | **Nothing** | **Nothing** in `AgentEscrow.sol` or `ChainListener` checks which model produced the work: `backend/app/agent.py` runs with `strict=False` (`expected_output_hash=None` in listener flow), and `canonical_hash` hashes the verifier's own inference payload rather than verifying an agent-committed output hash or model attestation. |
| 4 | **Prompt Injection** | Adversarial prompt text tricks the verifier LLM or evaluation judge into ignoring task rules or inflating `score`. | **Nothing** | **Nothing** stops prompt injection: `inference.py` forwards raw `prompt` directly as a single `"user"` message with no sandboxing, system delimiter isolation, or deterministic test harness. |
| 5 | **Verifier Laziness (Approves Everything)** | Rational verifier skips LLM inference ($c_{\text{verify}} > 0$) and rubber-stamps `score=100` on every bounty ("Verifier's Dilemma"). | **Nothing** | **Nothing** stops verifier laziness: on-chain `submitVerification` is permissionless, unbonded ($B = 0$), and unverified, so any EOA can submit `(score=100, bytes32(0), "match")` directly to `AgentEscrow` without running Groq. |
| 6 | **Challenger Griefing** | Malicious actor calls `slash(requestHash)` on valid, honest work to deny payout $R$ to `agent` (or requester colludes with challenger to refund $R$ after receiving output!). | **Nothing** | **Nothing** stops challenger griefing (critical vulnerability): `AgentEscrow.slash(bytes32)` (lines 123–137) lets **anyone** call `slash(requestHash)` unconditionally during the 24 h window without posting a challenger bond or fraud proof, immediately refunding $R$ to `requester` and setting `settled = true`. |
| 7 | **Verifier Collusion** | Agent bribes verifier (or agent *is* the verifier) to submit `score=100` for wrong output. | **Nothing** | **Nothing** stops verifier collusion: `AgentEscrow.submitVerification` holds no verifier bond $B$, enforces no identity separation between `agent` and `verifier`, and offers zero slash payoff to third-party challengers. |
| 8 | **Sybil Feedback (ERC-8004 `ReputationRegistry`)** | Attacker mints/funds many fresh EOAs from a single source to spam `giveFeedback(agentId, 100, ...)` and drown out real negative scores. | **Yes (Off-Chain Analysis Only)** | On-chain `ReputationRegistry` (`0x8004B663...`) intentionally permits permissionless `giveFeedback` (proven in live Step 5: `3` Sybil wallets + `1` control -> `75%` Sybil share, `survival_rate=0.220779`). Mitigated off-chain in `threat-model/survival.py` via `AgentEscrow` event proof + `detect_shared_first_funders` (`0` mismatches). |

---

## 3. Formal Incentive Model (`NEEDS HUMAN REVIEW`)

> **Status:** `NEEDS HUMAN REVIEW` — All algebraic derivations below rely on stated simplifying assumptions and must be independently checked before use in protocol parameters or publication.

### 3.1 Notation & Assumptions
Let:
- $R > 0$: Escrowed bounty reward paid to the agent if finalized.
- $B \ge 0$: Security bond posted by the agent/verifier (forfeited if validly slashed). *(In current deployed `AgentEscrow.sol`, $B = 0$.)*
- $k_h > 0$: Honest execution cost (compute/API cost for contracted model).
- $k_c \in [0, k_h)$: Dishonest / substituted execution cost (with cheating savings $\Delta k = k_h - k_c > 0$).
- $c > 0$: Challenger's total cost to verify off-chain and execute an on-chain dispute/slash transaction (inference cost + L2/L1 data gas).
- $p \in (0, 1]$: Probability that an invalid/dishonest submission is detected and validly slashed within `CHALLENGE_WINDOW` ($24\text{ h}$) given an active challenger.
- **Who Pays for a Challenge & Who Receives the Slashed Bond:**
  - **Challenge Cost ($c$):** Paid upfront out-of-pocket by the **challenger** (`msg.sender` submitting the dispute/re-execution), covering off-chain re-inference plus on-chain dispute/slash gas fees. (In a hardened protocol, the challenger also posts a dispute bond $B_{\text{chal}}$ that is returned on valid slash and forfeited on frivolous griefing.)
  - **Slashed Bond Payout:** In the bonded model, upon a successful slash, escrowed reward $R$ is refunded to the **requester**, and the forfeited agent/verifier bond $B$ is split: $\alpha B$ is paid to the winning **challenger** as a bounty, while $(1 - \alpha)B$ ($\alpha \in (0, 1)$, e.g. $\alpha = 0.5$) is burned or routed to a protocol treasury so neither agent nor requester can profit from self-slashing. *(In the unbonded prototype `AgentEscrow.sol`, $B = 0$ and the challenger receives `0`, while $R$ is refunded to `bounty.requester`.)*

**Assumptions:**
1. Actors are risk-neutral expected-utility maximizers.
2. Honest work is never slashed by false fraud proofs (zero false-slash rate under dispute-verified slashing; **note** the current prototype violates this because `slash()` has no fraud check).
3. At least one independent challenger monitors events with detection probability $p$ whenever challenging yields strictly positive expected net payoff.
4. No off-chain side-payments/bribes exceed $B$ unless verifier collusion is modeled explicitly.

### 3.2 Agent / Verifier Payoffs & Non-Cheating Condition (`NEEDS HUMAN REVIEW`)
- **Honest Strategy Utility:**
  $$E[U_{\text{honest}}] = R - k_h$$
- **Cheating Strategy Utility** (assuming slash refunds $R$ to requester and confiscates bond $B$):
  $$E[U_{\text{cheat}}] = (1 - p) R - p B - k_c$$

1. **Cheating Strictly Worse Than Honesty** ($E[U_{\text{cheat}}] < E[U_{\text{honest}}]$):
   $$(1 - p) R - p B - k_c < R - k_h \iff p(R + B) > k_h - k_c = \Delta k$$
   $$B > \frac{\Delta k}{p} - R \quad \text{(Non-Negative Bond: } B > \max\!\left(0, \frac{\Delta k}{p} - R\right)\text{)}$$
2. **Cheating Strictly Unprofitable vs. Abstaining** ($E[U_{\text{cheat}}] < 0$, required when $R < k_h$ or when cheating skips verification entirely):
   $$(1 - p) R - p B - k_c < 0 \iff B > \frac{(1 - p)R - k_c}{p}$$
   Notice when $k_c \approx 0$ (empty/cached output):
   $$B > \frac{1 - p}{p} R$$
   **Corollary for Current Prototype ($B = 0$):** With $B = 0$ and $k_c \approx 0$, $E[U_{\text{cheat}}] = (1 - p)R > 0$ for **every** $p < 1$! Without a slashable bond $B$, cheating remains strictly profitable whenever detection is imperfect ($p < 1$).

### 3.3 Challenger Profitability Condition (`NEEDS HUMAN REVIEW`)
Suppose an independent challenger inspects a suspect verification and triggers a valid fraud proof/slash at cost $c$ (receiving $\alpha B$ upon successful detection with probability $p$):
$$E[U_{\text{challenge}}] = p \cdot (\alpha B) - c$$
Challenging is strictly profitable ($E[U_{\text{challenge}}] > 0$) iff:
$$p \cdot \alpha B > c \iff B > \frac{c}{\alpha p} \quad \text{equivalently} \quad p > \frac{c}{\alpha B}$$
**Corollary for Current Prototype ($B = 0, \alpha = 0$):** Since challengers pay gas $c > 0$ and receive $0$ reward on `AgentEscrow.slash()`, $E[U_{\text{challenge}}] = -c < 0$: third-party challengers have strictly negative economic incentive (only the requester has an incentive to call `slash` to recover $R$, which simultaneously enables requester griefing!).

### 3.4 Joint Incentive-Compatibility Region (`NEEDS HUMAN REVIEW`)
Combining abstention-deterrence and challenger-liveness (assuming $k_c \approx 0$ worst case):
$$B > \max\!\left(\frac{1 - p}{p} R,\; \frac{c}{\alpha p}\right)$$
And to **stop challenger griefing** (Attack #6) in a hardened v3 contract, a challenger must post a dispute bond $B_{\text{chal}} > \frac{c_{\text{defense}}}{p_{\text{valid}}}$ forfeited if the agent's execution proves valid during on-chain/interactive verification (making $E[U_{\text{grief}}] = -B_{\text{chal}} - c < 0$).

---

## 4. Sensitivity Simulation (`threat-model/incentives.py`, `SIMULATED`)

Implemented in `threat-model/incentives.py`: sweeps $B$, $p$, and $c$ across `192` parameter configurations (`n = 200` stochastic trials per cell, `seed = 42`, `1,000` bootstrap resamples for `95%` CIs) comparing the analytical thresholds above against simulated equilibria (`SIMULATED`).
