# ERC-8004 Optimistic Verification Platform

Free-stack optimistic AI agent verification platform on **Base Sepolia (Chain ID `84532`)**, pairing an on-chain 24-hour challenge escrow (`AgentEscrow.sol` + `OptimisticValidationAdapter.sol`) with deterministic-settings Groq Cloud inference (`llama-3.3-70b-versatile`) orchestrated by LangGraph, FastAPI/SQLite indexing, a Next.js + wagmi frontend, and reproducible Sybil/zkML research artifacts.

---

## Quick Start (3 Commands)

```bash
cp .env.example .env
# Edit .env with your GROQ_API_KEY, testnet PRIVATE_KEY, and deployed AGENT_ESCROW_ADDRESS
docker compose up --build
```

Services started by `docker compose up --build`:
- `anvil`: Base Sepolia (`84532`) fork on `http://localhost:8545`
- `backend`: FastAPI + AsyncWeb3 listener on `http://localhost:8000` (`/health`, `/bounties`, `/ws/bounties`)
- `frontend`: Next.js App Router UI on `http://localhost:3000`
- `sybil-harness`: Dry-run Sybil harness container
- `benchmark`: DeepProve baseline + threat-model survival demo container

For offline frontend development without the backend running, set `NEXT_PUBLIC_USE_MOCK=true` in `.env`.

---

## Base Sepolia Faucet Instructions (Testnet Only)

> **Testnet only (`84532`). Never use mainnet or real funds.**

1. Add **Base Sepolia** (`Chain ID: 84532`, RPC: `https://sepolia.base.org`, Explorer: `https://sepolia.basescan.org`) to your browser wallet.
2. Fund both your requester wallet and agent/deployer testnet EOA via a free Base Sepolia faucet:
   - Coinbase Developer Platform Faucet: https://portal.cdp.coinbase.com/products/faucet
   - Alchemy Base Sepolia Faucet: https://www.alchemy.com/faucets/base-sepolia
3. Deploy `AgentEscrow` and `OptimisticValidationAdapter` to Base Sepolia (or your local Anvil fork):
   ```bash
   cd contracts
   forge script script/Deploy.s.sol:DeployScript --rpc-url $BASE_SEPOLIA_RPC_URL --broadcast
   ```
   Copy the deployed `AgentEscrow` address into `AGENT_ESCROW_ADDRESS` and `NEXT_PUBLIC_AGENT_ESCROW_ADDRESS` in `.env`.

---

## Groq API Key Instructions

1. Create a free account at https://console.groq.com and generate an API key (no credit card required; free tier limits: **30 RPM**, **1000 RPD** org-level).
2. Set `GROQ_API_KEY=<your_key>` and `GROQ_MODEL=llama-3.3-70b-versatile` in `.env`.
3. Backend inference connects to `https://api.groq.com/openai/v1` via the OpenAI Python SDK with `temperature=0`, `seed=42`, `max_tokens=512`, and `1s/2s/4s` exponential backoff on HTTP `429`/`5xx`.

---

## Running the Research Artifacts

Activate the Python environment (`.venv`) first:

1. **Sybil Injection Harness** (`sybil-harness/inject.py`):
   ```bash
   # Plan transactions without broadcasting
   python sybil-harness/inject.py --dry-run --count 5 --agent-id 1

   # Broadcast on Base Sepolia or local Anvil fork (writes sybil-harness/sybil-wallets.json)
   python sybil-harness/inject.py --count 5 --agent-id 1 --rpc http://127.0.0.1:8545 --funder-key $PRIVATE_KEY
   ```

2. **Optimistic Protocol Benchmark** (`benchmark/run_optimistic.py`):
   ```bash
   python benchmark/run_optimistic.py --request-hash 0x... --escrow-address $AGENT_ESCROW_ADDRESS --rpc $BASE_SEPOLIA_RPC_URL
   ```
   Writes `benchmark/results/optimistic_benchmark.csv` with `t_event`, `t_verify`, `t_finalize`, `latency_event_to_verify_s`, `gas_submit`, `gas_finalize`, `reward_wei`, and `lockup_wei_seconds`.

3. **DeepProve zkML Baseline** (`benchmark/run_deepprove.py`):
   ```bash
   python benchmark/run_deepprove.py
   ```
   Writes `benchmark/results/deepprove_baseline.csv` (using published baseline metrics with `source="published"` when a local `deepprove` binary is absent).

4. **Threat-Model Reputation Survival Analysis** (`threat-model/survival.py`):
   ```bash
   python threat-model/survival.py --demo
   ```
   Computes `survival_rate = verified_total / naive_total` and writes `threat-model/out/survival.png` and `threat-model/out/survival.json`.

---

## Known Limitations

- **Non-bit-exact LLM re-execution:** Groq `temperature=0` + `seed` is **NOT** bit-exact across independent runs. Re-execution mismatch rate must be measured empirically, not assumed zero.
- **Testnet-only ERC-8004 registries:** ERC-8004 Validation Registry (`0x8004CB39f29c09145F24Ad9dDe2A108C1A2cdfC5`) and Reputation Registry (`0x8004B663056A597Dffe9eCcC1965A193B7388713`) are testnet-only deployments; TEE attestation flows are pending, and interface signatures marked `TODO-VERIFY` should be confirmed before production upgrades.
- **DeepProve evaluation license:** DeepProve is free for **evaluation only**, not commercial use.
- **Dev-grade RPC SLA:** Public Base Sepolia RPC (`https://sepolia.base.org`, ~50 req/s) is dev-grade and does not provide a production SLA.

---

## License

Project source code is released under the **MIT License**. DeepProve benchmark baselines reference third-party software licensed for **evaluation only, not commercial use**.
