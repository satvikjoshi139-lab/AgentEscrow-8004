# Human Approval Gates (Evidence-Based Checklist)

Approval must be evidence-based: run the milestone verification script and inspect outputs before replying with the exact approval string.

Exact approval string to advance:
`APPROVED — proceed to Milestone <n+1>`

---

## M0 — Scaffold & Tooling Baseline
- **Allowed paths:** scaffold only: tree, foundry init, next init, `requirements.txt`, `.env.example`, `.gitignore`, `PROGRESS.md`
- **Command(s):**
  `./scripts/verify_m0.sh` (runs `forge build` and frontend `npm run build`, checks required scaffold files)
- **Pass criteria:**
  - `forge build` exits 0
  - `npm run build` in `frontend/` exits 0
  - `requirements.txt`, `.env.example`, `.gitignore`, `PROGRESS.md` exist
  - Script prints `PASS m0`

## M1 — Smart Contracts
- **Allowed paths:** `contracts/**`
- **Command(s):**
  `./scripts/verify_m1.sh` (runs `forge test -vvv && forge coverage`)
- **Pass criteria:**
  - All Forge tests pass (0 failures)
  - Coverage report completes with exit code 0
  - No mainnet config or real funds
  - Script prints `PASS m1`

## M2 — Agent & Inference Core
- **Allowed paths:** `backend/app/inference.py`, `backend/app/agent.py`, `backend/tests/**`
- **Command(s):**
  `./scripts/verify_m2.sh` (runs `pytest backend/tests -v`)
- **Pass criteria:**
  - `pytest backend/tests -v` exits 0 with all tests passing
  - Script prints `PASS m2`

## M3 — Chain Listener, DB & API
- **Allowed paths:** `backend/app/listener.py`, `backend/app/db.py`, `backend/app/main.py`, `backend/tests/**`
- **Command(s):**
  `./scripts/verify_m3.sh` (runs `pytest backend/tests -v`, boots `uvicorn`, checks `curl /health`, verifies SQLite row persistence)
- **Pass criteria:**
  - `uvicorn` starts cleanly and `/health` returns HTTP 200
  - SQLite database file and at least one table/row check succeed
  - Backend test suite passes
  - Script prints `PASS m3`

## M4 — Frontend Application
- **Allowed paths:** `frontend/**`
- **Command(s):**
  `./scripts/verify_m4.sh` (runs `npm run build` in `frontend/`)
- **Pass criteria:**
  - Production Next.js build succeeds with exit code 0 and no TypeScript/build errors
  - Script prints `PASS m4`

## M5 — Sybil Harness, Benchmark & Threat Model
- **Allowed paths:** `sybil-harness/**`, `benchmark/**`, `threat-model/**`
- **Command(s):**
  `./scripts/verify_m5.sh` (verifies `--help` runs on harness/benchmark/threat-model entrypoints and verifies generated CSV outputs in `benchmark/results/*.csv`)
- **Pass criteria:**
  - Entrypoint scripts respond to `--help` with exit code 0
  - Expected CSV output files exist and are non-empty
  - Script prints `PASS m5`

## M6 — Docker Compose, Docs & E2E Integration
- **Allowed paths:** `docker-compose.yml`, `README.md`, `.env.example`, cross-layer glue only
- **Command(s):**
  `./scripts/verify_m6.sh` (validates `docker compose config`, starts stack with `docker compose up -d --build`, checks service health and E2E testnet/local flow)
- **Pass criteria:**
  - `docker compose up` brings up all services cleanly
  - E2E transaction/flow verification succeeds on Base Sepolia (84532) or configured test target
  - Script prints `PASS m6`
