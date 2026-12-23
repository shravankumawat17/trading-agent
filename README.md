# Indian Investment Research Agent — G0 foundation

Private, local-first web application. G0 supplies canonical contracts and runnable synthetic examples for independent development. It has no live provider, paid inference, or trading execution. The durable production research flow is the CORE C1–C4 work package.

## Setup and run

From the repository root, install pinned dependencies:

```powershell
uv sync --project backend --locked
Set-Location apps/web
npm ci
Set-Location ../..
```

Start the fixture backend in one terminal:

```powershell
uv run --project backend uvicorn research_app.api:app --host 127.0.0.1 --port 8000
```

In another terminal, from `apps/web`, run `npm run dev`. The frontend binds localhost; open the port printed by Next.js. HTTP API `/health`, `/docs`, and `/openapi.json` are available on the backend. All fixture responses are explicitly synthetic. The fixture service is in memory and must not be used with actual investments. PostgreSQL is separately tested by G0; CORE owns durable API wiring.

## Verify

From repository root:

```powershell
uv run --directory backend pytest -q
uv run --project backend ruff check backend/src backend/tests
uv run --project backend python -m research_app.generate_contracts
uv run --project backend python -m research_app.generate_fixtures
Set-Location apps/web
npm run check:api
npm run typecheck
npm run lint
npm test
npm run build
```

Run the PostgreSQL integration instructions in `infra/POSTGRES.md` with an isolated disposable test database; when `TEST_DATABASE_URL` is absent the integration test is skipped explicitly. A skipped database test does not count as G0 verification. Do not reuse the owner's actual portfolio DB. See [contract baseline](docs/contract-baseline.md) for exact observed verification and ownership.

## Specification and interfaces

- [Shared project context](docs/specifications/agent-handoff/PROJECT_CONTEXT.md)
- [Approved integration procedure](docs/specifications/agent-handoff/INTEGRATION.md)
- `backend/src/research_app/contracts.py`: canonical typed models
- `backend/src/research_app/protocols.py`: data, finance, model, artifact and clock service interfaces
- `backend/src/research_app/fixtures.py`: synthetic fakes only
- `contracts/openapi.json` and `contracts/domain.schema.json`: machine-readable wire and domain schema
- `fixtures/api-examples.json`, `dataset.json`, `events.sse`: reproducible sample payloads
- `apps/web/src/api/generated/schema.ts`: generated API types

All four worktrees share a frozen contract. Use lane-specific specs and prompts; submit shared contract changes to CORE. Do not put tokens or real data into source, test fixtures or remote coding model context.
