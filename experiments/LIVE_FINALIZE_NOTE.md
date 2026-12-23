# Live finalize evidence (MEASURED-LIVE, Base Sepolia, 2026-12-07)
- v1 escrow 0x362A4db0D8a73843CCF1bfc4151cc8F71E119a51: 10 bounties finalized, blocks 68505490-68505702. Gas 50,418 in 9 transactions, 75,418 in the first. Cause of the 25,000 difference not established.
- v2 escrow 0x71777bdB1F16BF8173Ae6A32ec9915ffF830D080: 1 bounty finalized, tx 0x2cd634c60f348ffbcec833c5f9b4c789f9da50ed7743fab79aec10f11e9e5f7e, block 68506572, gas 47,852.
- All 11 bounties confirmed settled=True by finalize_live.py --dry-run after the runs.
- v1 table is reconstructed from the terminal log because the v2 run overwrote benchmark/results/finalize_live_results.csv. The v2 file is the script's own output.
- Not covered: no live slash; the bonded contract is not deployed.
