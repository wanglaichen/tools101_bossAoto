from __future__ import annotations

from datetime import datetime

from .config import settings


def now_local() -> datetime:
    return datetime.now(settings.timezone).replace(tzinfo=None)
