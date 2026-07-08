from app.config import settings
from app.main import app


async def test_rate_limit_returns_429_when_exceeded(client, monkeypatch):
    monkeypatch.setattr(app.state.limiter, "enabled", True)
    monkeypatch.setattr(settings, "rate_limit", "2/minute")

    responses = [
        await client.post("/query", json={"question": "anything"}) for _ in range(3)
    ]

    assert [r.status_code for r in responses[:2]] == [200, 200]
    assert responses[2].status_code == 429
