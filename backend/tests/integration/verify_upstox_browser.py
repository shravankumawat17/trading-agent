"""Browser acceptance against upstox_flow_harness.py (mocked upstream only)."""

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

output = Path("handoffs/integration/market-data-qa")
output.mkdir(parents=True, exist_ok=True)
checks = {}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("http://127.0.0.1:3012/research")
    page.evaluate("localStorage.setItem('ira-mode','auto')")
    page.reload()
    previous = output / "results.json"
    if previous.is_file():
        previous_run = json.loads(previous.read_text())["run_id"]
        assert page.request.get(f"http://127.0.0.1:3012/api/v1/runs/{previous_run}").status == 200
        checks["previous_run_survives_api_and_worker_restart"] = True
    page.get_by_text("Integrated · Upstox", exact=True).wait_for()
    page.get_by_label("Describe your research objective", exact=True).fill("Mock Upstox full flow")
    page.get_by_role("button", name="Start Research", exact=True).click()
    page.wait_for_url("**/runs/**")
    rid = page.url.rsplit("/", 1)[-1]
    for _ in range(50):
        result = page.request.get(f"http://127.0.0.1:3012/api/v1/runs/{rid}").json()
        if result["status"] in ["COMPLETE", "PARTIAL", "FAILED"]:
            break
        page.wait_for_timeout(300)
    assert result["status"] in ["COMPLETE", "PARTIAL"], result
    report = page.request.get(f"http://127.0.0.1:3012/api/v1/runs/{rid}/reports/1").json()
    assert any(c["instrument_id"] == "eq:NSE:INE001A01010" for c in report["candidates"]), report
    checks["browser_intake_to_pg_worker_upstox_snapshot_report"] = True
    page.reload()
    page.wait_for_timeout(1200)
    page.screenshot(path=str(output / "research.png"), full_page=True)
    page.goto("http://127.0.0.1:3012/assets/eq%3ANSE%3AINE001A01010")
    page.wait_for_timeout(1000)
    series = page.request.get("http://127.0.0.1:3012/api/v1/assets/eq%3ANSE%3AINE001A01010/series").json()
    assert len(series["candles"]) == 3 and not series["synthetic"], series
    assert str(series["candles"][0]["open"]) == "900", series
    assert str(series["candles"][0]["close"]) == "925", series
    checks["real_ohlc_from_mock_upstox_not_flat_candles"] = True
    assert "QA Alpha" in page.locator("body").inner_text()
    page.screenshot(path=str(output / "chart.png"), full_page=True)
    portfolio = page.request.post("http://127.0.0.1:3012/api/v1/portfolios", data={"title": "Mock live marks"}).json()
    pid = portfolio["id"]
    entry = page.request.post(
        f"http://127.0.0.1:3012/api/v1/portfolios/{pid}/entries",
        headers={"Idempotency-Key": "qa-fill-1"},
        data={
            "instrument_id": "eq:NSE:INE001A01010",
            "kind": "buy",
            "quantity": "4",
            "price_inr": "905",
            "fees_inr": "10",
            "executed_at": "2026-12-01T10:00:00Z",
        },
    )
    assert entry.status == 201, entry.text()
    summary = page.request.get(f"http://127.0.0.1:3012/api/v1/portfolios/{pid}/summary").json()
    assert summary["market_value_inr"] == "3700.00" and summary["unrealized_pnl_inr"] == "70.00", summary
    assert not summary["synthetic"]
    page.goto("http://127.0.0.1:3012/portfolio")
    page.wait_for_timeout(1000)
    assert "3,700" in page.locator("body").inner_text()
    page.screenshot(path=str(output / "portfolio.png"), full_page=True)
    checks["portfolio_marks_from_mock_upstox_via_pg_api"] = True
    checks["no_browser_page_errors"] = not errors
    assert not errors, errors
    output.joinpath("results.json").write_text(
        json.dumps(
            {
                "mode": "MOCKED UPSTOX HTTP / real API, PostgreSQL, worker and browser",
                "checks": checks,
                "run_id": rid,
                "report_outcome": report["outcome"],
                "errors": errors,
            },
            indent=2,
        )
    )
    browser.close()
print(json.dumps(checks))
