# Operating Contract
1. ONE milestone per turn. Never bundle milestones.
2. Before ANY edit, read AGENTS.md, PROGRESS.md, SCOPE.md, FROZEN.md.
3. Never edit a path not listed for the current milestone in SCOPE.md.
4. Never edit files from an APPROVED milestone.
5. Testnet only: Base Sepolia 84532. No mainnet. No real funds.
6. Free stack only. If a paid dependency seems required, STOP and ask.
7. End every turn with exactly: GATE-M<n> REQUESTED — awaiting approval
   then STOP. Do not continue.
8. Proceed ONLY if the human replies exactly:
   APPROVED — proceed to Milestone <n+1>
9. If context feels stale or files changed unexpectedly: re-read AGENTS.md,
   PROGRESS.md, SCOPE.md, FROZEN.md, then re-read the files you plan to edit.
10. Update PROGRESS.md before ending every turn.
11. FROZEN rule: Do NOT modify any file listed in `../FROZEN.md` or `contracts/src/AgentEscrow.sol`.
