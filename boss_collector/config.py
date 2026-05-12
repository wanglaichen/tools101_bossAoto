from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value


def _env_int(name: str, default: int) -> int:
    raw = _env(name, str(default))
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = _env(name, str(default))
    try:
        return float(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name, "true" if default else "false").strip().lower()
    return raw in {"1", "true", "yes", "on"}


class Settings:
    app_host: str = _env("APP_HOST", "127.0.0.1")
    app_port: int = _env_int("APP_PORT", 8787)
    timezone_name: str = _env("APP_TIMEZONE", "Asia/Shanghai")

    mysql_host: str = _env("MYSQL_HOST", "127.0.0.1")
    mysql_port: int = _env_int("MYSQL_PORT", 3306)
    mysql_user: str = _env("MYSQL_USER", "root")
    mysql_password: str = _env("MYSQL_PASSWORD", "")
    mysql_database: str = _env("MYSQL_DATABASE", "boss_jobs")
    mysql_charset: str = _env("MYSQL_CHARSET", "utf8mb4")
    database_url_override: str = _env("DATABASE_URL", "")

    browser_channel: str = _env("BROWSER_CHANNEL", "msedge")
    browser_profile_dir: Path = Path(_env("BROWSER_PROFILE_DIR", ".browser_profile"))
    browser_headless: bool = _env_bool("BROWSER_HEADLESS", False)

    default_max_pages: int = _env_int("COLLECTOR_DEFAULT_MAX_PAGES", 5)
    delay_min_seconds: float = _env_float("COLLECTOR_DELAY_MIN_SECONDS", 3.0)
    delay_max_seconds: float = _env_float("COLLECTOR_DELAY_MAX_SECONDS", 8.0)
    login_wait_seconds: int = _env_int("COLLECTOR_LOGIN_WAIT_SECONDS", 45)

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone_name)

    @property
    def database_url(self) -> str:
        if self.database_url_override:
            return self.database_url_override
        user = quote_plus(self.mysql_user)
        password = quote_plus(self.mysql_password)
        host = self.mysql_host
        port = self.mysql_port
        db = self.mysql_database
        charset = self.mysql_charset
        return f"mysql+pymysql://{user}:{password}@{host}:{port}/{db}?charset={charset}"

    @property
    def browser_profile_path(self) -> Path:
        path = self.browser_profile_dir
        if not path.is_absolute():
            path = BASE_DIR / path
        return path


settings = Settings()
