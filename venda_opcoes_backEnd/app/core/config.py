"""Application configuration."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_DATA_DIR = REPO_ROOT / "data"


class Settings(BaseSettings):
    """Central settings loaded from environment / .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Covered Call Analyzer"
    app_version: str = "1.0.0"
    api_prefix: str = "/api"

    database_path: str = str(DEFAULT_DATA_DIR / "market.db")

    brapi_token: str = ""
    brapi_base_url: str = "https://brapi.dev/api"
    brapi_timeout_seconds: float = 20.0

    # B3 market defaults (user-overridable in every calculation)
    trading_days_per_year: int = 252
    default_risk_free_rate: float = 0.1325
    default_brokerage_per_order: float = 0.0
    default_b3_emoluments_rate: float = 0.0003
    default_income_tax_rate: float = 0.15

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Initial watched B3 tickers requested by user
    initial_tickers: list[str] = [
        "PETR4",
        "BBSE3",
        "ABCB4",
        "ITSA4",
        "TAEE3",
        "CPFE3",
        "TIMS3",
    ]

    @property
    def resolved_database_path(self) -> Path:
        raw = Path(self.database_path)
        if raw.is_absolute():
            return raw
        return (BACKEND_DIR / raw).resolve()

    @property
    def sqlite_url(self) -> str:
        db_path = self.resolved_database_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.as_posix()}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
