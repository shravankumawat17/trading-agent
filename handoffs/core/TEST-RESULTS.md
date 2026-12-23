# CORE Lane Verification Results (C1–C4)

Executed on 23 December 2026 in `C:\Users\shrav\.codex\worktrees\stock-g0-core\stock-predictor` (`lane/core`) against isolated PostgreSQL `16.16` on `127.0.0.1:55433`.

| Command | Exit | Result |
|---|---|---|
| `uv sync --project backend --locked` | 0 | `Installed 32 packages` cleanly into `lane/core/backend/.venv` |
| `.\infra\postgres-local.ps1 -Action TestAll -Port 55433 -BinaryDirectory "C:\projects\stock predictor\.local\postgres-test-binary\runtime\bin"` | 0 | PostgreSQL `16.16`, blank DB `research_g0_d82558a31e0b40ebb4d6f1bcc457dc31`, **`19 passed, 1 warning in 5.23s`** (no skips; 1 Starlette `httpx` deprecation warning) |
| `.\infra\postgres-local.ps1 -Action Stop -Port 55433` | 0 | Test PostgreSQL server shut down cleanly |
| `ruff check` & `ruff format --check` | 0 | Clean after auto-formatting and minor lint fixes |
