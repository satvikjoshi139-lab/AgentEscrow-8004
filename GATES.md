# Milestone Gates (M1–M6)

- **M1**: `forge test -vvv --match-contract AgentEscrowV2` (plus old `AgentEscrow` tests green, `forge coverage >= 90%` on V2)
- **M2**: `pytest backend/tests/test_checker.py -v`
- **M3**: End-to-end on Anvil fork of Base Sepolia + `pytest backend/tests -v`
- **M4**: `npm run build` in `frontend/`
- **M5**: `contracts/script/DeployV2.s.sol` + `benchmark/deploy_run.py` -> 20 real bounties on Base Sepolia (`benchmark/results/deployment.csv`, `benchmark/results/determinism.csv`, `benchmark/results/DEPLOYMENT_NOTES.md`)
- **M6**: `report/chapter6.md` populated from M5 CSVs, `report/figures/*` generated, `demo/RUNBOOK.md` dry-run executed
