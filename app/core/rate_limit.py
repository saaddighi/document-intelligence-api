from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import settings

limiter = Limiter(key_func=get_remote_address, enabled=settings.rate_limit_enabled)


def dynamic_rate_limit() -> str:
    """Read live so tests/ops can change settings.rate_limit without restarting."""
    return settings.rate_limit
