# Literature Leads To Verify (`UNVERIFIED`)

> **Policy:** No citations in this project are assumed verified until a human author checks the primary source, exact publication venue, year, authors, and quantitative claims below.

| ID | Topic | Claim To Verify Against Primary Source | Status |
|---|---|---|---|
| `REF-01` | ERC-8004 ("Trustless Agents") Standard | Exact specification authors, EIP number/status, IdentityRegistry / ReputationRegistry / ValidationRegistry interface evolution (`validationRequest`, `validationResponse`, `giveFeedback`). | `UNVERIFIED` |
| `REF-02` | ERC-8004 Sybil & Invalid-Feedback Empirical Shares | Empirical Sybil share (`73.5%`–`90.6%`) and invalid-feedback range (`15.8%`–`86.8%`) referenced in `threat-model/survival.py` lines `39` and `97`–`98` — locate exact paper/dataset, chain snapshot dates, and methodology. | `UNVERIFIED` |
| `REF-03` | DeepProve ZKML Prover/Verifier Baseline | Exact prover throughput (`GPT-2: 174 tok/min`, `Gemma 3: 86 tok/min`, `Distributed: 1855 tok/min`, verification `1–3.7s`) and evaluation-only license terms cited in `benchmark/results/deepprove_baseline.csv`. | `UNVERIFIED` |
| `REF-04` | Optimistic ML / opML Verification Protocols | Verify opML / interactive fault-proof dispute game bonding and fraud-proof window economics for LLM inference (comparison to our 24 h optimistic window). | `UNVERIFIED` |
| `REF-05` | Non-Determinism in LLM Decoding & GPU Floating-Point Nondeterminism | Verify primary literature showing greedy decoding (`temperature=0`, fixed `seed`) still produces non-zero cross-batch/MoE/floating-point output divergence (consistent with our observed `openai/gpt-oss-20b` `summary` mismatch rate of `0.55` in `experiments/determinism_summary.csv`). | `UNVERIFIED` |
| `REF-06` | Optimistic Verifier's Dilemma / Lazy Verifiers | Verify primary game-theoretic papers analyzing "verifier's dilemma" when challenge/verification cost $c > 0$ and cheating probability approaches zero at equilibrium. | `UNVERIFIED` |
