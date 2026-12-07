# Bonded protocol summary (MEASURED-LOCAL-EVM, --via-ir --optimize)
1. Prototype attacks S1-S9: 9/9 behave as asserted against the existing AgentEscrow.
2. Bonded contract: 16/16 scenario tests pass, including S10 griefing and S11 colluding attestor (both directions).
3. Invariants I1-I3 hold over 256 runs / 128,000 calls; I4 liveness test passes.
4. BondedAgentEscrow.sol coverage 100% (lines, statements, branches, functions) under --ir-minimum.
5. Median gas: createBounty 320,617; submitWork 84,981; challenge 106,003; attest 85,788; finalize 60,961; withdraw 39,863.
6. Theorem 5 payout check: 6/6 cells pass (n=300 and 600).
7. Theorem 1 payout check: 15/18 at the preregistered tolerance (both n); post-hoc 3-SE criterion 23/24 across runs.
8. Trial count reduced from 2,000 to 600; tolerance and seeds unchanged.
9. Not evaluated: strategic behaviour, Slither, testnet deployment, m>1 challengers.
10. Status: NEEDS HUMAN REVIEW for the theory checks.
