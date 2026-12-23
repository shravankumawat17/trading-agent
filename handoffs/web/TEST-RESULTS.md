# WEB Lane Verification Results

Executed on 23 December 2026 in `C:\Users\shrav\.codex\worktrees\stock-g0-web\stock-predictor\apps\web` (`lane/web`).

| Command | Exit | Result |
|---|---|---|
| `npm ci` | 0 | `added 64 packages, and audited 65 packages` (locked dependencies) |
| `npm run check:api` | 1 | Diff solely from Windows `core.autocrlf=true` converting 2,208 LF lines to CRLF in `schema.ts` during `git worktree add` (see CR-WEB-01) |
| `npm run typecheck` | 0 | `next typegen && tsc --noEmit` passed with 0 errors |
| `npm run lint` | 0 | `biome lint .` — `Checked 24 files`, 0 errors, 1 minor CSS specificity warning |
| `node --test scripts/*.test.mjs` | 0 | `3 pass, 0 fail` (`api-smoke.test.mjs` + `sse-replay.test.mjs`) |
| `npm run build` | 0 | `Next.js 16.3.8 (Turbopack)` production build succeeded (see background build log) |
