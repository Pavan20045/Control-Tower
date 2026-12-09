from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "mysql+pymysql://root:password@localhost:3306/control_tower"
    ai_provider: str = "mock"
    ai_api_key: str = ""
    ai_model: str = "gpt-4o-mini"
    ai_timeout_seconds: float = 15.0
    ai_max_retries: int = 3
    ai_rate_limit_per_min: int = 30
    log_level: str = "INFO"
    environment: str = "development"


settings = Settings()
