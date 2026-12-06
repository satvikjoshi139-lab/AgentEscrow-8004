# Milestone Scope Lock

M0 | scaffold only: tree, foundry init, next init, requirements.txt, .env.example, .gitignore, PROGRESS.md | verify: forge build && npm run build
M1 | contracts/** | verify: forge test -vvv && forge coverage
M2 | backend/app/inference.py, backend/app/agent.py, backend/tests/** | verify: pytest backend/tests -v
M3 | backend/app/listener.py, backend/app/db.py, backend/app/main.py, backend/tests/** | verify: uvicorn boot + curl /health + sqlite row
M4 | frontend/** | verify: npm run build
M5 | sybil-harness/**, benchmark/**, threat-model/** | verify: --help runs + CSVs written
M6 | docker-compose.yml, README.md, .env.example, cross-layer glue only | verify: docker compose up + E2E tx

RULE: needing a path outside the current row = STOP and ask.
