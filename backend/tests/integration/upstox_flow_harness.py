"""Local QA server: actual API/PG/worker with explicitly mocked Upstox HTTP only.

Run directly with DATABASE_URL pointing at an isolated migrated test database.
Never use this harness to qualify real Upstox connectivity.
"""

from __future__ import annotations

import gzip
import json
import os
import threading
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import httpx
import uvicorn

from research_app.ingestion.artifacts import MemoryArtifactStore
from research_app.ingestion.http import ProviderHTTPClient
from research_app.ingestion.pipeline import DataPipeline
from research_app.ingestion.rights import UPSTOX_POLICY
from research_app.ingestion.upstox import UpstoxAdapter

IDENT = "eq:NSE:INE001A01010"


def upstream(request):
    now = datetime.now(UTC)
    if request.url.host == "assets.upstox.com":
        rows = [
            {
                "instrument_key": "NSE_EQ|INE001A01010",
                "exchange": "NSE",
                "segment": "NSE_EQ",
                "isin": "INE001A01010",
                "name": "QA Alpha (Mock Upstox)",
                "trading_symbol": "ALPHA",
                "instrument_type": "EQ",
                "lot_size": 1,
                "tick_size": "0.05",
                "security_type": "NORMAL",
            }
        ]
        return httpx.Response(200, content=gzip.compress(json.dumps(rows).encode()))
    if "historical-candle" in request.url.path:
        rows = [
            [(now - timedelta(days=d)).replace(hour=0, minute=0, second=0).isoformat(), 900, 930, 890, 925, 1000]
            for d in [3, 2, 1]
        ]
        return httpx.Response(200, json={"status": "success", "data": {"candles": rows}})
    if "market-quote" in request.url.path:
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "NSE_EQ:ALPHA": {
                        "instrument_token": "NSE_EQ|INE001A01010",
                        "last_price": 925,
                        "timestamp": (now - timedelta(seconds=30)).isoformat(),
                        "volume": 1000,
                    }
                },
            },
        )
    raise AssertionError(f"Unexpected upstream path {request.url.path}")


@asynccontextmanager
async def mock_adapter():
    client = ProviderHTTPClient(
        policy=UPSTOX_POLICY, token_provider=lambda: "FAKE_QA_TOKEN", transport=httpx.MockTransport(upstream)
    )
    adapter = UpstoxAdapter(client, pipeline=DataPipeline(MemoryArtifactStore()))
    try:
        yield adapter
    finally:
        await adapter.aclose()


def main():
    os.environ["DATA_PROVIDER"] = "upstox"
    os.environ["MODEL_PROVIDER"] = "fake"
    os.environ["SEED_GOLDEN_FIXTURE"] = "0"
    from research_app.runtime import market_data

    market_data.market_adapter = mock_adapter
    from research_app.api import create_app
    from research_app.runtime.service import IntegratedService
    from research_app.runtime.worker import run_worker_tick

    service = IntegratedService(os.environ["DATABASE_URL"])
    service.ensure_initialized()

    def worker():
        while True:
            run_worker_tick(service)
            time.sleep(0.1)

    threading.Thread(target=worker, daemon=True).start()
    uvicorn.run(create_app(database_url=os.environ["DATABASE_URL"]), host="127.0.0.1", port=8011)


if __name__ == "__main__":
    main()
