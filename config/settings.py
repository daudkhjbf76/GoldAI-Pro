from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings
from pydantic import ConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    APP_NAME: str = "GoldAI"
    DEBUG: bool = False
    DATABASE_URL: str = "sqlite+aiosqlite:///./database/goldai.db"
    LOG_LEVEL: str = "INFO"
    SECRET_KEY: str = "your-secret-key-change-in-production"
    ENV_FILE: str = ".env"
    # Maximum allowed risk per trade as percentage of account (used by reasoning/risk checks)
    MAX_RISK_PERCENT: float = 2.0

    # Alert configuration
    ALERT_NOTIFY_ON_SIGNAL: bool = True
    ALERT_CHANNELS: str = "telegram"
    ALERT_ON_ALL_SIGNALS: bool = False
    ALERT_MIN_CONFIDENCE: float = 50.0
    ALERT_MIN_PASS_RATE: float = 50.0
    # Minimum rule pass rate required to allow signal-based order placement by default
    SIGNAL_MIN_PASS_RATE: float = 100.0
    ALERT_EMAIL_RECIPIENT: Optional[str] = ""
    ALERT_SUBJECT_PREFIX: str = "GoldAI Signal"

    # Email alert configuration
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = True
    SMTP_FROM_EMAIL: str = ""

    # Telegram alert configuration
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""

    # Firebase push notification configuration
    FIREBASE_SERVER_KEY: str = ""
    FIREBASE_DEVICE_TOKEN: str = ""

    model_config = ConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def database_path(self) -> Path:
        """Return the resolved path to the SQLite database file."""
        if self.DATABASE_URL.startswith("sqlite+"):
            return Path(self.DATABASE_URL.split("///", 1)[-1]).resolve()
        return Path("./database/goldai.db").resolve()


settings = Settings()
