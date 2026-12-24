from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from research_app.api import create_app
from research_app.runtime import notifications_feed


def test_notifications_feed_and_ai_brief_with_mocked_sources(monkeypatch) -> None:
    now = datetime.now(UTC)

    def fake_fluct(entry, req_now, timeout):
        _ticker, symbol, _name, inst_id = entry
        if symbol != "RELIANCE":
            return None
        return notifications_feed.NotificationItem(
            id="fluct:test-reliance",
            category="fluctuation",
            severity="high",
            direction="up",
            title="RELIANCE rallied +2.45% (INR 1,320.00)",
            summary="Reliance Industries moved +2.45% from previous close 1,288.43 to INR 1,320.00.",
            symbol="RELIANCE",
            instrument_id=inst_id,
            price_inr="1320.00",
            change_pct=2.45,
            source="Yahoo Finance",
            url="https://finance.yahoo.com/quote/RELIANCE.NS",
            published_at=now,
        )

    def fake_rss(feed, req_now, timeout, limit=8):
        _, category, source_label = feed
        if category == "ai_news":
            return [
                notifications_feed.NotificationItem(
                    id="ai_news:test-1",
                    category="ai_news",
                    severity="high",
                    direction="up",
                    title="Indian IT majors expand enterprise AI deployments",
                    summary="TCS and Infosys report new generative AI wins.",
                    symbol="AI & TECH",
                    source=source_label,
                    url="https://example.com/ai-news",
                    published_at=now,
                )
            ]
        return [
            notifications_feed.NotificationItem(
                id="news:test-1",
                category="news",
                severity="medium",
                direction="neutral",
                title="Nifty 50 holds steady ahead of RBI policy review",
                summary="Banking and energy stocks lead early gains.",
                symbol="MARKET",
                source=source_label,
                url="https://example.com/market-news",
                published_at=now,
            )
        ]

    monkeypatch.setattr(notifications_feed, "_FEED_CACHE", None)
    monkeypatch.setattr(notifications_feed, "_AI_BRIEF_CACHE", None)
    monkeypatch.setattr(notifications_feed, "_fetch_ticker_fluctuation", fake_fluct)
    monkeypatch.setattr(notifications_feed, "_fetch_rss_feed", fake_rss)
    monkeypatch.setattr(notifications_feed, "_fetch_optional_news_api", lambda req_now, timeout: ([], None))
    monkeypatch.setenv("MODEL_PROVIDER", "fake")

    app = create_app(database_url="")
    client = TestClient(app)

    res = client.get("/api/v1/notifications?category=all&limit=20&refresh=true")
    assert res.status_code == 200
    payload = res.json()
    categories = [it["category"] for it in payload["items"]]
    assert "ai_brief" in categories
    assert "fluctuation" in categories
    assert "ai_news" in categories
    assert "news" in categories

    ai_only = client.get("/api/v1/notifications?category=ai_news&limit=10")
    assert ai_only.status_code == 200
    assert all(it["category"] == "ai_news" for it in ai_only.json()["items"])

    brief_res = client.post("/api/v1/notifications/ai-brief", json={"focus": "AI stocks"})
    assert brief_res.status_code == 200
    brief_data = brief_res.json()
    assert brief_data["category"] == "ai_brief"
    assert "AI stocks" in brief_data["title"]
