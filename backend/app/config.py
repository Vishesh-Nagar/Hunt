from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    """Application configuration loaded from environment or .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    github_gist_token: str = ""
    github_gist_id: str = ""
    env: str = "development"
    scrape_interval_minutes: int = 360
    connections_csv_path: str = str(DATA_DIR / "connections.csv")
    sqlite_db_path: str = str(DATA_DIR / "hunt.db")
    cors_origins: str = "http://localhost:3000"


settings = Settings()
