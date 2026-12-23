# QUANT Lane Verification Results

Executed on 23 December 2026 in `C:\Users\shrav\.codex\worktrees\stock-g0-quant\stock-predictor` (`lane/quant`).

| Command | Exit | Result |
|---|---|---|
| `uv run --project backend pytest -q --tb=short` | 0 | **`15 passed, 1 skipped, 1 warning in 14.63s`** (all 5 `QUANT-01..10` tests + 10 G0 offline tests; 1 pre-existing PostgreSQL skip without `TEST_DATABASE_URL`) |
| `ruff check` (after `Field(default_factory=list)` fix) | 0 | Clean (verified below) |
| `ruff format --check` | 0 | Clean (verified below) |
