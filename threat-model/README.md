# Threat Model: On-Chain Verification & Shared-First-Funder Survival Analysis

Because ERC-8004 `ReputationRegistry.giveFeedback(...)` is permissionless on Base Sepolia (`0x8004B663056A597Dffe9eCcC1965A193B7388713`), any newly generated EOA can post inflated feedback scores. `threat-model/survival.py` no longer trusts a manual `verified` CSV column; instead, it derives each reviewer's `verified` status dynamically from two checks:

1. **On-Chain `AgentEscrow` Participation (`collect_escrow_verified_evidence`)**
   - Queries `BountyCreated`, `VerificationSubmitted`, and `Finalized` events on `AgentEscrow` in bounded `<= 450`-block windows (avoiding Base Sepolia RPC `413 Payload Too Large` errors).
   - A reviewer is considered escrow-backed only if its address (as bounty requester, agent, or verifier with `score > 0`) appears in `VerificationSubmitted` (or `Finalized` when `--require-finalized` is set).

2. **Shared-First-Funder Sybil Clustering (`detect_shared_first_funders`)**
   - Resolves each reviewer's initial native-ETH funder (`first_funder`) via on-chain block transaction inspection (`--funder-from-block` / `--funder-to-block`) and/or a recorded injection trace (`--sybil-trace`, e.g. `sybil_receipts.json`), excluding canonical OP-Stack bridge contracts (`0x4200...0007`, `0x4200...0010`).
   - Any non-bridge funder supplying initial gas to `>= 2` distinct reviewers is flagged as a `shared_sybil_funders` cluster; all reviewers funded by it fail verification (`shared_funder_sybil = True`).

3. **Combined Derivation Rule & CSV Cross-Check**
   ```
   derived_verified = has_escrow_proof AND NOT is_shared_funder_sybil
   ```
   - If the input CSV still contains a `verified` column, `survival.py` retains it solely as an optional cross-check reported under `onchain_verification_diagnostics.csv_crosscheck` (`matches`, `mismatches`) without trusting it for score aggregation.

## Example Usage (Measured-Live Base Sepolia Dataset)
```powershell
.venv\Scripts\python.exe threat-model/survival.py `
  --input D:\LLM_Block_Chain_EXPORT\experiments\reviews_real.csv `
  --escrow-address 0x362a4db0d8a73843ccf1bfc4151cc8f71e119a51 `
  --from-block 68044400 --to-block 68045200 `
  --sybil-trace D:\LLM_Block_Chain_EXPORT\experiments\sybil_receipts.json `
  --out-dir D:\LLM_Block_Chain_EXPORT\experiments\threat_real_verified
```
