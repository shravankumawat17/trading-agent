# Third-Party Assets & Provenance — `lane/web`

No new npm packages were added to `apps/web/package.json` or `apps/web/package-lock.json`.

| Asset / Resource | Source | Purpose | Runtime Requests | Notes / License |
|---|---|---|---|---|
| Spline 3D Viewer script | `https://unpkg.com/@splinetool/viewer@1.9.54/build/spline-viewer.js` | Owner-supplied interactive 3D hero robot (`frontend references/herorobot.html`) | Loaded only on `/` when `prefers-reduced-motion` is off and user has not toggled Static view | External visual dependency supplied by owner; static inline SVG fallback renders offline/blocked |
| Spline Scene | `https://prod.spline.design/kZDDjO5HuC9GJUM2/scene.splinecode` | Owner-supplied 3D robot scene | Same as above (plus Spline's own `process.js` / `process.wasm` chunks) | Owner responsible for scene usage permission per `herorobot.html` note |
| Fonts (`Inter`, `JetBrains Mono`) | `next/font/google` (Next.js built-in optimizer) | UI typography & monospace IDs/digests | Bundled by Next.js at build time | SIL Open Font License |
| UI Icons (`src/components/ui/Icons.tsx`) | Authored inline SVG (`1.75px` stroke) | Navigation, actions, status affordances | Zero external requests | Project-local, zero dependency |
| Reference Screenshots (`frontend references/*.png`) | Owner-supplied local inspiration screenshots | Layout direction (light adaptation) | Zero runtime requests | Design pattern inspiration only; no logos or proprietary code copied |
