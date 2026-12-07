# Amendment to PREREGISTRATION_bonded.md (dated 2026-12-07) - POST-HOC
1. Trial count reduced from the preregistered 2,000 to 600 per cell. At 2,000 trials each cell exceeded Foundry's per-test gas cap and the run did not finish.
2. Results under the preregistered fixed tolerance (|emp-theory| <= 0.05 ETH): Theorem 5 passed 6/6 cells at n=300 and n=600. Theorem 1 passed 15/18 at both n=300 and n=600, with a different 3 cells failing each time. Tolerance and seeds were NOT changed.
3. A Python replay (experiments/theorem1_replay.py) reproduces the failing cells. The fixed tolerance is a constant while the standard error scales with (R+B), so it is statistically too tight at large B.
4. POST-HOC criterion, labelled as such: |emp-theory| <= 3 SE. Under it 23/24 cells pass across both runs; plausible_d1.0_B0 at n=600 has z=3.02. No sign errors in any cell.
5. Scope: this checks payout accounting given FAR/FRR as inputs (gas price 0, B_c = 0). It does not test strategic behaviour or equilibrium. Status: NEEDS HUMAN REVIEW.
6. Forge prints a THM1 log line only for cells that pass the fixed-tolerance assertions, so the 3 failing cells at n=600 (plausible_d1.0_*) have no logged emp/theory values; their diffs come from assertion messages.
7. Replay check: for the 9 logged cells at n=600, replay theory values match Forge exactly; empirical gaps match exactly in 7 cells and within 16 wei (float rounding in the CSV) in 2.
