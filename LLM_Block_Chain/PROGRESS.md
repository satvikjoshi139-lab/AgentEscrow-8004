| Milestone | Status | Files | Verification cmd | Verification result | Known issues | Commit |
|---|---|---|---|---|---|---|
| M0 | APPROVED | .env.example, backend/**, benchmark/**, contracts/**, frontend/**, sybil-harness/inject.py, threat-model/** | `forge build && npm run build && python -c "import fastapi, web3, langgraph, openai"` | PASS (Solc 0.8.39 compiled 2 files; Next.js 15.5.29 build 5/5 static pages; IMPORTS_OK) | Frontend uses webpack + Tailwind v3 + system fonts for Node 18.20.8 & offline build compatibility; docker-compose.yml and root README.md deferred to M6 per SCOPE.md | approved |
| M1 | APPROVED | contracts/foundry.toml, contracts/src/interfaces/IValidationRegistry.sol, contracts/src/AgentEscrow.sol, contracts/src/OptimisticValidationAdapter.sol, contracts/test/MockValidationRegistry.sol, contracts/test/AgentEscrow.t.sol, contracts/script/Deploy.s.sol | `cd contracts && forge test -vvv && forge coverage` | PASS (13/13 tests incl. 256 fuzz runs; AgentEscrow.sol 100.00% line/branch/func coverage; OptimisticValidationAdapter.sol 100.00% line/branch/func coverage) | `IValidationRegistry.getValidationResponse` return tuple marked TODO-VERIFY against deployed Base Sepolia registry | approved |
| M2 | APPROVED | backend/app/inference.py, backend/app/agent.py, backend/tests/test_inference.py, backend/tests/test_agent.py | `pytest backend/tests -v` | PASS (8 passed in 2.19s; mocked Groq inference & 429/5xx backoff) | Real Groq API call not executed in this session (`GROQ_API_KEY` unset) | approved |
| M3 | APPROVED | backend/app/db.py, backend/app/listener.py, backend/app/main.py, backend/tests/test_api_and_listener.py | `uvicorn backend.app.main:app + /health + SQLite + pytest backend/tests -v` | PASS (pytest 10 passed in 3.10s sandboxed & 1.91s non-sandboxed; uvicorn boot OK; HTTP 200 {"status":"ok","chain_id":84532}; 1 VERIFIED row in platform.db) | `test_api_and_listener.py` falls back to direct ASGI + zero-loop coroutine stepping when Windows sandbox blocks `socket.socketpair()`, while using `TestClient` + `asyncio.run` normally; SQLite queried via Python `sqlite3` | approved |
| M4 | APPROVED | frontend/package.json, frontend/lib/mock.ts, frontend/lib/wagmi.ts, frontend/components/*, frontend/app/layout.tsx, frontend/app/page.tsx, frontend/app/bounty/[hash]/page.tsx, frontend/app/agents/page.tsx, frontend/app/dashboard/page.tsx | `cd frontend && npm run build` + `npm run dev` route check | PASS (Next.js 15.5.29 build 7/7 pages; `next dev` HTTP 200 on `/`, `/bounty/[hash]`, `/agents`, `/dashboard`) | Uses mock data in M4 (`Create Bounty` submit disabled until M6); `injected` imported from `wagmi` to avoid optional `@wagmi/connectors` `@x402/*` peer deps | approved |
| M5 | APPROVED | sybil-harness/inject.py, benchmark/metrics.py, benchmark/run_optimistic.py, benchmark/run_deepprove.py, threat-model/survival.py | `inject.py --help/--dry-run` + `run_optimistic.py --help` + `run_deepprove.py` + `survival.py --demo` | PASS (all 4 CLI checks exit 0; `deepprove_baseline.csv` written; `survival.png` & `survival.json` written with survival_rate=0.147496, sybil_share=0.82) | `REPUTATION_REGISTRY_ABI` (`newFeedback`) marked TODO-VERIFY; DeepProve stub writes published baseline (evaluation-only license); live testnet tx not broadcast in M5 | approved |
| M6 | APPROVED | .env.example, docker-compose.yml, README.md, backend/Dockerfile, frontend/Dockerfile, frontend/lib/api.ts, frontend/components/CreateBountyForm.tsx, frontend/app/page.tsx, frontend/app/bounty/[hash]/page.tsx, frontend/app/dashboard/page.tsx | `docker compose up -d --build` + `docker compose ps` + `forge test -vvv` + `pytest backend/tests -v` + `npm run build` + local Anvil E2E tx | PASS (5/5 Compose services `Up (healthy)`: `anvil`, `backend`, `frontend`, `sybil-harness`, `benchmark`; `frontend` HTTP 200; `/health` HTTP 200; Forge 13/13; pytest 10/10; Next build 7/7; local Anvil E2E `createBounty` + `submitVerification` + DB VERIFIED) | E2E tx ran against local `anvil --chain-id 84532` with stubbed inference (`GROQ_API_KEY` & `PRIVATE_KEY` unset); public Base Sepolia live tx requires user `.env` keys | approved |

## M1 Gas Snapshot (`AgentEscrowTest::test_GasSnapshot`)
- `createBounty`: `153434` gas
- `submitVerification`: `196071` gas
- `finalize`: `78830` gas
- `slash`: `68734` gas

## Post-Approval Fixes (Reopened 2026-12-06)
- **Status:** APPROVED (reopened & verified 2026-12-06; `M1`, `M2`, `M5`, `M6` re-marked APPROVED)
- **Summary of Changes & Verification:**
  - `M1` (`contracts/**`): Updated `IValidationRegistry.sol` (`validationRequest` `0xaaf400c4`, `validationResponse(..., bytes32 tag)` `0x30e5993a`, `getValidationStatus` `0xff2febfc`, `getIdentityRegistry`), `AgentEscrow.sol`, `OptimisticValidationAdapter.sol` (`validationRequest` prior to `validationResponse` + `onERC721Received` + `bytes32` decoding), `MockValidationRegistry.sol` (configurable fallback), `AgentEscrow.t.sol`, and `Deploy.s.sol` (`0x8004C269D0A5647E51E121FeB226200ECE932d55`, `USE_MOCK_REGISTRY` toggle). Verified via `forge test -vvv` (13/13 PASS), `forge coverage` (100% lines/branches/funcs on `AgentEscrow.sol` & `OptimisticValidationAdapter.sol`), and Anvil fork of Base Sepolia against `0x8004C269D0A5647E51E121FeB226200ECE932d55`. Existing live `AgentEscrow` (`0x362a4db0...`) left untouched (`AgentEscrow v2` deployment awaits human confirmation).
  - `M2` (`backend/app/inference.py`, `backend/app/agent.py`, `backend/tests/**`): Switched default Groq model to `openai/gpt-oss-20b` with fallback to `openai/gpt-oss-120b` on model-unavailable errors; added `strict=True` mode in `agent.py` requiring `expected_output_hash` match (`missing-expected-hash` -> score `0` when omitted). Verified via `pytest backend/tests -v` (12/12 PASS).
  - `M5` (`benchmark/run_optimistic.py`, `benchmark/finalize_live.py`, `threat-model/survival.py`, `threat-model/README.md`): Added `450`-block chunked log querying (with adaptive halving to `<=200` on HTTP `413`), `--to-block`, and RPC retry/backoff to `run_optimistic.py` (live Base Sepolia scan `68044402`–`68045200` succeeded with 0 `413` errors); added `benchmark/finalize_live.py` with `CHALLENGE_WINDOW` time-guard (`--dry-run` verified against Base Sepolia); updated `threat-model/survival.py` & documented in `threat-model/README.md` to derive `verified` from on-chain `AgentEscrow` events + shared-first-funder check (0 mismatches vs control crosscheck; `--demo` intact).
  - `M6` (`.env.example`, `.env`): Updated `VALIDATION_REGISTRY_ADDRESS=0x8004C269D0A5647E51E121FeB226200ECE932d55`, `USE_MOCK_REGISTRY=false`, and `GROQ_MODEL=openai/gpt-oss-20b` (no secrets added to `.env.example`). Note: `docker compose up -d` & `docker compose ps` await user starting Docker Desktop (`dockerDesktopLinuxEngine` pipe not running).

## v2 Deployment (Approved 2026-12-06)
- **Status:** COMPLETE (Phase 3 Broadcast + Phase 4 Live Smoke Test + Phase 5 Recorded 2026-12-06; zero early finalization)
- **Deployment Separation:**
  - **v1 (`0x362a4db0d8a73843ccf1bfc4151cc8f71e119a51`):** Holds the original 10 pending bounties against `MockValidationRegistry` (`0x72216dee38Fa454d660386ED67A96E6B7f613870`); earliest finalize `2026-12-07T04:19:10+00:00` UTC (`2026-12-07T09:49:10+05:30` IST). Untouched.
  - **v2 (`0x71777bdB1F16BF8173Ae6A32ec9915ffF830D080`):** Real-registry deployment on Base Sepolia (`84532`) linked to `ValidationRegistry` proxy `0x8004C269D0A5647E51E121FeB226200ECE932d55` (`USE_MOCK_REGISTRY=false`).
- **v2 Deployed Contracts & Receipts (Block `68067711`):**
  - `AgentEscrow` (v2): `0x71777bdB1F16BF8173Ae6A32ec9915ffF830D080` — deploy tx `0xfb006876a87ad730cb4cf4f076fcf1a6982a81de7e67b564ed28d4a836ea4cf6` (`gasUsed=1,651,860`, `status=1`)
  - `OptimisticValidationAdapter` (v2): `0x4d733bA52d5cEc3014591c5dB5B25F4E0970F0a9` — deploy tx `0x4e5db7336f9185cae458d7d7b3ddcc209529482aac16291a2ee03ae3725e2ff5` (`gasUsed=1,035,479`, `status=1`)
  - Basescan verification: skipped (`BASESCAN_API_KEY` / `ETHERSCAN_API_KEY` not configured)
- **v2 Live 1-wei Smoke Test:**
  - `request_hash`: `0x28e70566eaf7bab388026cc74b01d75da6c990aa02e549a50b70660c50b54fd4` (`reward=1 wei`, `escrow.registeredAgentId=2625`)
  - `createBounty` tx: `0x84824d9ffa7cdf763aaec1eb14cea5000e5bdceaeba0b90e15396badd777dc09` (block `68068106`, `gasUsed=139,367`, `status=1`)
  - `submitVerification` tx: `0xa87e5cff135aa292ae6ebfae5379b7003cced19855ebf08c4fab67f85a1bf214` (block `68068146`, `gasUsed=411,055`, `status=1`)
  - On-chain checks: `ValidationRequest` (`1` log) & `ValidationResponse` (`1` log) verified on `0x8004C269D0A5647E51E121FeB226200ECE932d55`; `adapter.trustSignal(request_hash) == true`; `getValidationStatus` score `100`
  - `challengeDeadline`: `1796621890` (`2026-12-07T05:38:10+00:00` UTC / `2026-12-07T11:08:10+05:30` IST)
  - Earliest v2 finalize: `1796621891` (`2026-12-07T05:38:11+00:00` UTC / `2026-12-07T11:08:11+05:30` IST)

## Pending Actions
- **v1 Finalize (`10` bounties, mock registry `0x72216dee38Fa454d660386ED67A96E6B7f613870` on `AgentEscrow` `0x362a4db0d8a73843ccf1bfc4151cc8f71e119a51`):**
  - Run after `2026-12-07T04:19:10Z` UTC (`2026-12-07T09:49:10+05:30` IST):
  ```powershell
  .venv\Scripts\python.exe benchmark\finalize_live.py
  ```
- **v2 Finalize (`1` bounty, real registry `0x8004C269D0A5647E51E121FeB226200ECE932d55` on `AgentEscrow` `0x71777bdB1F16BF8173Ae6A32ec9915ffF830D080`):**
  - Run after `2026-12-07T05:38:11Z` UTC (`2026-12-07T11:08:11+05:30` IST):
  ```powershell
  .venv\Scripts\python.exe benchmark\finalize_live.py --v2
  ```

## Limitations
- v1 benchmark and lifecycle results (10 live bounties on `0x362a4db0d8a73843ccf1bfc4151cc8f71e119a51`) were measured against `MockValidationRegistry`, whereas v2 (`0x71777bdB1F16BF8173Ae6A32ec9915ffF830D080`) was tested against the real Base Sepolia ERC-8004 `ValidationRegistry` proxy (`0x8004C269D0A5647E51E121FeB226200ECE932d55`), and the v2 live evidence currently consists of a single `1`-wei smoke test (`createBounty` + `submitVerification`, awaiting 24h `CHALLENGE_WINDOW` expiry for `finalize`).

## Research Core: Threat/Incentive Model & Output-Equivalence Evaluation (Reopened 2026-12-06)
- **Status:** PHASE 2A CHECKPOINTED (`M2` re-marked `APPROVED` `2026-12-06`; `M5` paused cleanly at Groq `200,000` TPD cap with `1,698/2,400` rows complete; Phase 2 checkers not started)
- **Summary of Changes (`M2`, `M5`, `eval/**`, `experiments/**`):**
  - `M2` (`backend/app/inference.py`, re-marked **APPROVED** `2026-12-06`): Minimal update recording Groq `system_fingerprint` (`LAST_SYSTEM_FINGERPRINT`, optional `include_system_fingerprint`, `temperature`, `system_prompt`); verified `pytest backend/tests -v` (`12/12` PASS).
  - `M5` / Phase 2A (`experiments/PREREGISTRATION.md`, `eval/build_tasks.py`, `eval/tasks.jsonl`, `eval/generate.py`, `eval/outputs.jsonl`, `eval/checkpoint.json`, `eval/spot_check.json`):
    - Amended `experiments/PREREGISTRATION.md` with capped `<= 900` Groq calls/day design (`200` tasks, `3` outputs/class/task = `2,400` total; `840` Groq calls).
    - Generated `eval/tasks.jsonl` (`200` tasks, `40`/type, `50/50` fixed-seed tune/test split; all `40` `code` gold solutions pass unit tests and `120` subtle bugs fail).
    - Ran `eval/generate.py --daily-cap 900`: completed `489` Groq calls (`1,698` total rows: `arithmetic`/`factual`/`code` 100% complete at `60`/cell in test; `summarization` `42/42/39/39` in test; `open_ended` `0/0/0/0` in test) before stopping cleanly on Groq `openai/gpt-oss-20b` `200,000` tokens/day limit (`351` Groq calls remaining).
    - `10%` spot-check (`eval/spot_check.json`, `n=170/1,698`): `169/170` agreements (`99.41%` agreement rate).
    - Resume command after Groq TPD window reset: `.venv\Scripts\python.exe eval\generate.py --daily-cap 900`.
  - `M5` / Phase 2B (Local Checkers & Held-Out Eval, `2026-12-06`, zero Groq calls):
    - Amended `experiments/PREREGISTRATION.md` (cluster bootstrap by `task_id`, tune-only thresholds, programmatic adversary caveat, `tfidf_cosine` fallback for missing `sentence-transformers`/`scikit-learn`).
    - Built `eval/label_audit.csv` (`30` `paraphrased_correct` rows: `15` `factual`, `15` `summarization`, empty `human_label`).
    - Evaluated `exact_hash`, `normalized_hash`, `tfidf_cosine` (fitted on `tune`), and `code_unit_tests` on `1,698` rows (`arithmetic`, `factual`, `code`, partial `summarization`; `open_ended` and LLM judge deferred): saved `experiments/equivalence_raw.csv`, `experiments/equivalence_summary_v1.csv`, `results/equivalence_roc_curves.png`, and `results/equivalence_far_frr.png`. `code_unit_tests` achieved `FRR=0.000`, `FAR_sub=0.000`, `FAR_clr=0.000`, `AUC=1.000`; no tested local checker met both `FRR<=0.15` and `FAR<=0.10` on `arithmetic`, `factual`, or `summarization`.
  - `M5` / Adversary Ladder (`adversary-ladder` branch, `2026-12-06`, zero Groq calls, zero chain txs):
    - Amended `experiments/PREREGISTRATION.md` (Section 6: `plausible_wrong` vs held-out `evasive_wrong`, hypotheses `H-A/B/C`, `2,000` cluster bootstraps, separate `FRR_correct`/`FRR_paraphrased`, continuous-only `ROC-AUC`).
    - `eval/audit_rows.py` -> `experiments/audit_v2.csv`: `summarization` marked `EXCLUDED` (`subtly_wrong` has `40/63` empty rows -> `test_non_empty=13 < 30`; `clearly_wrong` `test_non_empty=29 < 30`); `open_ended` `0` rows (`EXCLUDED`).
    - `eval/adversary.py` (seeds `42` & `7`, `SYNTHETIC`) -> `eval/adversary_outputs.jsonl` (`480` rows across `arithmetic` & `factual`); `eval/outputs.jsonl` untouched.
    - `eval/extract_checker.py` -> `experiments/equivalence_adversary_raw_v2.csv`, `experiments/equivalence_adversary_summary_v2.csv`, `experiments/paper_tables_v2.csv`, `results/adversary_ladder_far_v2.png`. Held-out `test`: `router_hardened` achieved `FRRc=0.000, FRRp=0.050, FAR_plausible=0.000` (H-A) and `FAR_evasive=1.000` (H-B) on `arithmetic+factual`; `code_unit_tests` achieved `0.000` FRR/FAR on `code` (H-C).
    - `eval/guard_tables.py`: `PASS` (`23` rows, `43` cols, no pooled FRR, binary AUCs `NaN`).
    - `eval/bond_table.py` -> `experiments/bond_table_v2.csv` (`164` rows; `58` `None` point / `64` `None` upper-CI; `0/200,000` payoff mismatches).
    - `eval/theory_check.py` -> `experiments/theory_check_v2.csv`, `results/theory_notes.md` (`NEEDS HUMAN REVIEW`; `0/200,000` Theorem 5 mismatches; multi-challenger bounty split raises $\pi^*_m > \pi^*_1$ while preserving $\rho^*$).
- **Phase 1 Deliverables (`threat-model/**`, `experiments/**`, `references_todo.md`):**
  - [experiments/PREREGISTRATION.md](experiments/PREREGISTRATION.md): Pre-registered hypotheses, sample sizes (`n=200/cell` simulation; `200` eval tasks `50/50` tune/test), metrics, bootstrap CIs, and Groq quota note.
  - [references_todo.md](references_todo.md): `6` `UNVERIFIED` literature leads (`REF-01`–`REF-06`) with exact verification claims.
  - [threat-model/THREAT_MODEL.md](threat-model/THREAT_MODEL.md): Actors, prototype/bonded assumptions, safety/liveness goals, `8` enumerated attacks mapped to current prototype defenses, and formal `B/R/c/p/alpha` derivations (`NEEDS HUMAN REVIEW`).
  - [threat-model/incentives.py](threat-model/incentives.py): Swept `192` `(B, p, c)` cells (`n=200` trials/cell, `seed=42`, `1,000` bootstrap resamples; `SIMULATED`), producing `threat-model/out/incentives_sensitivity.csv` (`31,120` B) and `threat-model/out/incentives_sensitivity.png` (`173,744` B). Confirmed `0.0` third-party catch rate when `B=0` (`24` unbonded cells) vs `91` joint IC cells when $B > \max(\frac{1-p}{p}R, \frac{c}{\alpha p})$.

