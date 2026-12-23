# DATA lane third-party provenance

## Copied source code

**None.** No third-party source code was copied into the repository by the DATA lane. All parser, normalization, HTTP, rights, registry, calendar, pipeline and adapter code under `backend/src/research_app/{ingestion,instruments}/` is original implementation written for this lane against the frozen G0 contracts and public documentation.

## Upstream review performed

- Per `docs/specifications/05-upstream-code-reuse.md` / reuse register, the OpenBB V5 typed fetcher and historical standard model were inspected during design to check approach and license compatibility. No files, code or notices were copied; no OpenBB dependency was added.
- No vendor SDKs, paid data packages, scraping libraries or additional MCP servers were added.

## Documentation / source references consulted (not copied as code)

- Upstox developer documentation (checked 2026-12-23): Analytics Token, Historical Candles V3, Instruments, Full Market Quote, Company Fundamentals API, News, Rate Limits, Private data usage policy.
  - `https://upstox.com/developer/api-documentation/announcements/analytics-token/`
  - `https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/`
  - `https://upstox.com/developer/api-documentation/instruments/`
  - `https://upstox.com/developer/api-documentation/get-full-market-quote/`
  - `https://upstox.com/developer/api-documentation/announcements/company-fundamentals-api/`
  - `https://upstox.com/developer/api-documentation/get-news/`
  - `https://upstox.com/developer/api-documentation/rate-limiting/`
  - `https://upstox.com/developer/api-documentation/api-usage-policy/`
- AMFI NAV download and terms of use:
  - `https://www.amfiindia.com/net-asset-value/nav-download`
  - `https://www.amfiindia.com/terms-of-use`
- RBI DBIE: `https://data.rbi.org.in/`
- MoSPI: `https://www.mospi.gov.in/`
- NSE terms of use (`https://www.nseindia.in/static/nse-terms-of-use`, timed out on 2026-12-23; automation therefore disabled) and NIFTY Indices reports (`https://www.niftyindices.com/reports`)
- G0 project contracts and docs within this repository (`docs/contract-baseline.md`, `contracts/*.json`, `backend/src/research_app/contracts.py`, `backend/src/research_app/protocols.py`).

## Licenses / notices

No third-party code or data files are redistributed in this commit. Synthetic fixtures in `backend/tests/data/` were authored for this lane and contain no real provider payloads. Provider terms and rights metadata are recorded in `backend/src/research_app/ingestion/rights.py` and `handoffs/data/CAPABILITY-MATRIX.md`.
