# AgentEscrow-8004

An optimistic escrow prototype for verifying AI agent work on [ERC-8004](https://eips.ethereum.org/EIPS/eip-8004) (Trustless Agents), plus the security analysis and experiments that go with it.

> **Status: research prototype. Do not use with real funds.**
> The analysis in this repo shows the deployed escrow contract is **not secure** (see [Key findings](#key-findings)). It is a testnet prototype and the subject of a security study, not a production contract.

## What this is

ERC-8004 gives AI agents on-chain identity, reputation and validation registries, but does not say *how* an agent's work should be verified. This project builds an escrow on Base Sepolia where a bounty is released to the agent after a 24-hour challenge window unless it is slashed, then asks what such a design must satisfy to be secure rather than merely functional.

**How the prototype works**

1. A requester calls `createBounty(requestHash, agent)` and locks a reward `R`. A 24-hour challenge deadline starts.
2. A verifier service listens for `BountyCreated`, re-runs the prompt (LangGraph + Groq, `openai/gpt-oss-20b`), and calls `submitVerification(...)`, which forwards a `validationRequest` / `validationResponse` to an ERC-8004 validation registry.
3. After the deadline, `finalize` pays the agent if the bounty was verified. Before the deadline, `slash` refunds the requester.

## Repository layout

| Folder | Contents |
| --- | --- |
| `LLM_Block_Chain/` | Main project workspace: contracts, backend verifier service and experiments |
| `LLM_Block_Chain_EXPORT/` | Cleaned export of the project, including experiment data (e.g. Sybil-wallet harness data) |
| `labels_work/` | Labelling work for the output-equivalence task set |

## Key findings

From the accompanying manuscript, *"Verifying AI Agent Work on ERC-8004: Adversarial Analysis, Incentive Bounds, and the Limits of Output-Equivalence Checking"* (draft, not peer reviewed):

**1. The deployed escrow is insecure.** Nine attack scenarios executed against the compiled bytecode show:

- Payout does not depend on the agent's output or the recorded score. A bounty verified with score 0 still pays the agent.
- Any address can call `slash` and refund the requester during the window, and a rational requester always does.
- The agent can verify its own work, and the first `submitVerification` call wins with no correction path.
- `requestHash` can be squatted, and a bounty that is never verified is locked forever.

**2. Bond bounds depend on checker quality.** A bond deters an attack class only if the checker's Youden index `J = 1 − FAR − FRR` is positive. The required bond is `B* = Δk / (ρ·J) − R`. If `J ≤ 0`, no bond can deter the attack.

**3. Output-equivalence checkers are weak on free text** (120 tasks, four adversary strengths, cluster-bootstrap 95% intervals):

| Checker | Result |
| --- | --- |
| Exact / normalized hash | Reject 98–100% of correct paraphrases |
| TF-IDF similarity | Accepts 28–81% of wrong answers, depending on adversary strength |
| Heuristic answer extractor | 0% accepted on the attacks it was tuned against, **100%** on a held-out attack family |
| Unit tests (code) | No errors, but this is a ceiling by construction |

**4. Conclusion.** Optimistic verification of agent work should start from typed canonical outputs and executable specifications. Free-text equivalence checking is an open problem, not a parameter to tune.

## Live deployment (Base Sepolia)

Live runs characterise cost and latency, not security: 10 bounties on a mock registry and one smoke test against the real ERC-8004 validation registry. Median event-to-verification latency was about 5.1 s; `createBounty` costs about 139k gas. No live `finalize` or `slash` transaction was executed; those are evidenced only on a local fork and in a local EVM.

## Limitations

- Adversaries are programmatic templates, not adaptive LLM agents.
- Small templated task set (arithmetic, factual recall, Python code); summarization and open-ended writing are excluded.
- The bonded protocol proposed in the paper is **specified but not implemented or evaluated**.
- Paraphrase labels were not independently human-validated.

## Reproducing the results

Attack scenarios (S1–S9), checker experiments and bond tables are produced by scripts from the manuscript's artifact bundle (`sol/compile.js`, `adv_contract.py`, `exp_v3.py`, `figs.py`). They run offline and need no network access. Set `REPO` to the repository root, for example:

```bash
REPO=/path/to/repo node sol/compile.js
python3 adv_contract.py
REPO=/path/to/repo python3 exp_v3.py
REPO=/path/to/repo python3 figs.py
```

## Related work

- [ERC-8004: Trustless Agents](https://eips.ethereum.org/EIPS/eip-8004)
- Truebit (optimistic verification games and the verifier's dilemma)
- opML (fraud proofs for ML inference)
- TOPLOC (locality-sensitive hashing for verifiable inference)

## Notes on secrets and data

The `.gitignore` excludes virtual environments, `.env` files, keys, model weights and archives. Wallet files in the Sybil harness contain public addresses and transaction hashes only.

## Citation

Manuscript draft, 6 December 2026. Not peer reviewed. Citation details will be added once the paper is published.
