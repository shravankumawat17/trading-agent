# Web foundation

This is the G0 Next.js App Router and TypeScript skeleton. The root page is an explicit placeholder for the WEB worktree, which owns the complete user experience.

Use Node.js 24 or later. Run commands here:

```powershell
npm ci
npm run generate:api
npm run check:api
npm run lint
npm run typecheck
npm test
npm run build
npm run dev
```

The local Next.js commands disable Next.js telemetry. If an interrupted install leaves a native optional dependency absent, run `npm install --include=optional` to restore it before verification.

The API schema is generated out of the root canonical `contracts/openapi.json` using the pinned `openapi-typescript` CLI. Do not hand-edit `src/api/generated/schema.ts`. The app rewrites same-origin `/api/v1/*` requests to the configured local backend; set `BACKEND_URL` when its port differs. Dev and production start scripts bind to loopback.

No trading, external credentials, live provider data, or inference occurs in the scaffold.
