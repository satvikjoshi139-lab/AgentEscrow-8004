# AgentEscrow-8004

Code, data and analysis for the manuscript **"The Equivalence Gap: Verification and Incentive Limits in Optimistic ERC-8004 Agent Escrows"** (manuscript draft v7, 7 December 2026).

The repository contains an optimistic escrow prototype for AI-agent work on [ERC-8004](https://eips.ethereum.org/EIPS/eip-8004) (Trustless Agents), a Foundry re-implementation of the nine attack scenarios, a bonded escrow design tested on a local EVM, and the human-audited evaluation of output-equivalence checkers.

> **Security warning.** The deployed prototype (`AgentEscrow`) is insecure by design and by the paper's own executed analysis. Payout ignores the agent's output and score, any address can refund the requester, and an unverified bounty is locked forever. **Do not use it, or the bonded design, with real funds.** The bonded design has been tested only on a local EVM, not deployed and not evaluated against adaptive adversaries.

Reproduction: see [REPRODUCE.md](REPRODUCE.md). Citing: see [CITATION.cff](CITATION.cff) (DOI to be added after the Zenodo release).

---

## What the paper claims

Each claim carries the paper's evidence level: **(R)** re-derived from files in this repository, **(P)** taken from the pipeline's committed summary files without recomputation, **(†)** carried from an earlier manuscript.

| # | Claim | Key numbers | Level | Where |
|---|-------|-------------|-------|-------|
| 1 | The prototype pays regardless of output or score, lets anyone slash, and can lock funds permanently (nine scenarios S1 to S9). | 9 of 9 Foundry attack tests pass; gas 196,983 (S6) to 598,763 (S7). | † (Foundry replication R) | `LLM_Block_Chain/contracts/test`, `labels_work/bonded_tests.json` |
| 2 | A bond deters an attack only if the checker's Youden index J = 1 − FAR − FRR is positive; the required bond diverges as J → 0. | Theorems 1, 2; B*/R = δ/(ρJ) − 1. | R (algebra) | Paper Section 5 |
| 3 | Programmatic labels mostly agree with a human rater, but not on natural factual outputs. | 105/116 decided rows (90.5%), Cohen's κ = 0.81; 95.7% on generated rows; 65% on natural factual rows. | R | `labels_work/label_audit_v3_human.csv` |
| 4 | Against human labels, hashing rejects every correct answer; a whole-word extractor is wrong in both directions; TF-IDF ranks wrong summaries above correct ones. | Hash FRR 1.000; extractor FRR 0.146, FAR 0.250; TF-IDF AUC 0.140 [0.017, 0.305] (36 summary rows). | R | Paper Sections 7, 8 |
| 5 | Re-scoring the iterative-attacker logs with an output-level validity check changes the headline. | Dense-embedding attacker "wins" are all correct answers: 0/31 tasks, not the reported 0.323. Hedged outputs beat the hardened extractor (8/31) and TF-IDF (6/31). | R (heuristic gate, no human audit) | `experiments/pair_attacker_adaptive2_raw.csv` |
| 6 | Thresholds fitted on a small tune split generalize poorly. | Embedding natural FAR 0.028 on tune vs 0.206 on test. | R / P | Paper Table 11 |
| 7 | Live and fork runs measure cost and latency, not security. | 10 v1 bounties plus 1 v2 bounty finalized on Base Sepolia; no live slash executed. `finalize` 50,418 gas. | R | `experiments/optimistic_live.csv`, `finalize_live_v*` |
| 8 | A local-EVM bonded design passes its scenario and payout-accounting tests. | 16 scenario tests pass; BondedAgentEscrow coverage 100% under `--ir-minimum`. | R | `LLM_Block_Chain/contracts` |

**Practical conclusion of the paper:** verify typed, canonical outputs and executable specifications, and treat free-text equivalence as an open problem rather than a parameter to tune.

## Known limitations (stated in the paper)

- The audit has a **single rater** and is **not verifiably blind**; inter-rater agreement was not measured.
- The natural-output sample covers 10 factual tasks and is an existence proof, not a rate.
- The output-level re-scoring in Table 10 is a string-match heuristic that no human has audited.
- The Best-of-N arm, the LLM-judge matrix and the second-annotator pass did not run (API caps reached). The attacker ran only 31 tasks for five rounds, and success was still rising.
- Mechanism-design theorems 3 and 5 and the multi-challenger formula still need expert review. The Theorem 1 Monte-Carlo check is inconclusive at its preregistered tolerance (9 of 12 cells at each trial count).
- In the full Foundry suite (40 tests), 39 pass and 1 fails: the prototype reentrancy test under `--via-ir --optimize`. The paper attributes this to a test-clock artefact but has not confirmed it.
- The first two threshold-selection scripts disagree on the TF-IDF thresholds; the cause is unresolved (paper Section 3.5).
- References [2] and [7] had not been re-checked at the time of the draft.

## Repository layout

> The descriptions below follow the paper's appendix (Appendix A). Folder contents were not inspected when this file was written, so check them against the actual tree and edit any entry that is off.

| Path | Contents |
|------|----------|
| `labels_work/` | Human audit sheet `label_audit_v3_human.csv` (120 rows, 65 tasks), Foundry result JSON, related label-audit files. |
| `LLM_Block_Chain/contracts/` | Solidity: `AgentEscrow`, `OptimisticValidationAdapter`, `BondedAgentEscrow`; Foundry tests (`test/`), scripts (`script/`), `foundry.toml`, `PROPERTIES.md`. `lib/` holds vendored third-party dependencies (forge-std, OpenZeppelin). |
| `LLM_Block_Chain/backend/` | Python verifier service (LangGraph with Groq) that listens for `BountyCreated`. |
| `LLM_Block_Chain/eval/` | Checkers and embedding checker (`checkers.py`, `embedding_checker.py`). |
| `LLM_Block_Chain/experiments/`, `LLM_Block_Chain_EXPORT/experiments/` | Raw and summary experiment files (determinism, live lifecycle, fork lifecycle, bonded scenarios, theory checks, Sybil receipts). |
| `LLM_Block_Chain_EXPORT/data/` | Data inventories, including the Sybil harness. |
| `LLM_Block_Chain_EXPORT/logs/` | Terminal logs: `forge_test.log`, `forge_coverage.log`, `pytest_backend.log`. |
| `LLM_Block_Chain/frontend/`, `scripts/` | Frontend and helper scripts. |
| `LLM_Block_Chain/.cache_models/` | Cached files of the embedding model. Re-download by name instead (see below). |

## Models and external services

- Generator and re-execution: `openai/gpt-oss-20b` (temperature 0, seed 42) via Groq. The repository's default `llama-3.3-70b-versatile` was unavailable for the API key used.
- Attackers: `openai/gpt-oss-120b` (4 tasks, token cap), `qwen/qwen3.8-27b` (31 tasks). Natural errors: `allam-2-7b`.
- Dense checker: `BAAI/bge-small-en-v1.5`, snapshot `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, used as published (no fine-tuning).
- No language model was trained or fine-tuned. Only checker thresholds were fitted, on a tune split disjoint from the test split.
- Chain: Base Sepolia (chain id 84532).

## Data and secrets

- The repository holds no private keys. `sybil-wallets*.json` contain only public addresses and transaction hashes.
- API keys are read from environment variables. Never commit a `.env` file.

## Licence

Code is released under the MIT licence (see [LICENSE](LICENSE)). Vendored dependencies under `LLM_Block_Chain/contracts/lib/` keep their own licences.

## Status

This is the artifact for a manuscript draft, not an audited or production system. The manuscript's author names were withheld for double-blind review in the draft; this repository is public and carries the maintainer's name.
