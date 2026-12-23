# WEB Lane Verification Results

Executed on 23 December 2026 in `C:\Users\shrav\.codex\worktrees\stock-g0-web\stock-predictor\apps\web` (`lane/web`).

| Command / Check | Exit | Result |
|---|---|---|
| `npm ci` | 0 | `added 64 packages, and audited 65 packages` (locked dependencies) |
| `npm run check:api` | 1 | Diff solely from Windows `core.autocrlf=true` converting 2,208 LF lines to CRLF in `schema.ts` during `git worktree add`. Normalized LF content verified byte-for-byte identical to `main`. `.gitattributes` added on `lane/core` (resolves `CR-WEB-01` upon integration). |
| `npm run typecheck` | 0 | `next typegen && tsc --noEmit` passed with 0 errors |
| `npm run lint` | 0 | `biome lint .` — `Checked 24 files`, 0 errors, 1 minor CSS specificity warning |
| `node --test scripts/*.test.mjs` | 0 | `3 pass, 0 fail` (`api-smoke.test.mjs` + `sse-replay.test.mjs`) |
| `npm run build` | 0 | `Next.js 16.3.8 (Turbopack)` production build succeeded (all 8 routes) |
| Live SSR smoke (`127.0.0.1:3001`) | 0 | HTTP `200` on `/`, `/history`, `/portfolio`, `/settings`, `/assets/EQ-A`, `/assets/MF-A`, `/assets/GOLD-F` |
| API rewrite observation | Note | `next.config.ts` evaluates `BACKEND_URL` at build time (default `http://127.0.0.1:8000`). Run the fixture backend on port `8000` (or set `BACKEND_URL` before `npm run build`). |
| Interactive Chrome DevTools QA (`WEB-10`) | BLOCKED (external) | Browser subagent reported `ENOENT: DevToolsActivePort` — Chrome is not running with remote debugging enabled (`chrome://inspect/#remote-debugging`). Re-run once Chrome remote debugging is enabled. |
