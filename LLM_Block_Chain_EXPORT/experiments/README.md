# Experiment Results — ERC-8004 Optimistic Verification Platform

> **PROTOTYPE DISCLAIMER (Hard Rule 5):** The verifier in this repository scores `100` whenever Groq returns non-empty text (without a committed reference `expected_output_hash` to compare against) and does not compare against an agent's committed output. Results in this folder measure **THIS PROTOTYPE**, not a finished optimistic-verification mechanism.

## Dataset Labels
- `MEASURED-LIVE (Base Sepolia)`: Live transactions and API calls on Base Sepolia (`84532`) or Groq Cloud.
- `MEASURED-LOCAL-FORK`: Live execution against a local Anvil fork of Base Sepolia.
- `SIMULATED-TIME`: Local Anvil fork using `evm_increaseTime` / `evm_mine` to fast-forward the 24h challenge window.
- `PUBLISHED`: Published third-party baselines (e.g., DeepProve).
- `SYNTHETIC`: Generated via `--demo` synthetic distribution.
- `SEED/TEST`: Test fixtures injected during development.
