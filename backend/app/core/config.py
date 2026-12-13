from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=_ROOT_ENV,
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_url: str = "mysql+pymysql://root:password@localhost:3306/control_tower"
    public_demo_read_only: bool = False
    allow_short_demo_passwords: bool = False
    cors_origins: list[str] = Field(default_factory=list)
    demo_planner_token: SecretStr | None = None
    demo_support_token: SecretStr | None = None
    demo_supervisor_token: SecretStr | None = None
    app_db_pool_size: int = Field(default=5, ge=1)
    app_db_max_overflow: int = Field(default=10, ge=0)
    app_db_pool_timeout: float = Field(default=30, gt=0)
    ai_provider: str = "mock"
    ai_api_key: str = Field(default="", repr=False)
    ai_secondary_api_key: SecretStr | None = None
    ai_model: str = "gpt-4o-mini"
    ai_base_url: str = "https://api.openai.com/v1"
    ai_timeout_seconds: float = 15.0
    ai_max_retries: int = 3
    ai_rate_limit_per_min: int = 30
    log_level: str = "INFO"
    environment: str = "development"
    render: bool = False

    @property
    def local_demo(self) -> bool:
        return not self.render and self.environment.strip().lower() in {"development", "test"}

    @property
    def allowed_origins(self) -> list[str]:
        local = ["http://localhost:5173"] if self.local_demo else []
        return list(dict.fromkeys([*local, *self.cors_origins]))

    @model_validator(mode="after")
    def validate_hosted_settings(self) -> "Settings":
        for origin in self.cors_origins:
            url = urlsplit(origin)
            if (
                not url.hostname
                or url.scheme not in ({"http", "https"} if self.local_demo else {"https"})
                or url.username is not None
                or origin != f"{url.scheme}://{url.netloc}"
                or any(char.isspace() for char in origin)
                or "*" in origin
            ):
                raise ValueError("CORS_ORIGINS must contain exact origins without paths")
        return self

    def reviewer_credential_minimum(self, role: str, *, session_exchange: bool = False) -> int:
        """Keep shorter passwords inside opted-in synthetic demo browser sign-in."""
        if self.local_demo:
            return 1
        if (
            session_exchange
            and self.public_demo_read_only
            and self.allow_short_demo_passwords
            and role in {"planner", "supervisor"}
        ):
            return 9
        return 32

    def validate_reviewer_credentials(self) -> None:
        if not self.local_demo:
            planner = self.demo_planner_token.get_secret_value() if self.demo_planner_token else ""
            support = self.demo_support_token.get_secret_value() if self.demo_support_token else ""
            if (
                not _valid_reviewer_credential(
                    planner, self.reviewer_credential_minimum("planner", session_exchange=True)
                )
                or not _valid_reviewer_credential(support)
                or planner == support
            ):
                raise ValueError("Set two distinct strong reviewer credentials for hosted mode")
            if self.demo_supervisor_token is not None:
                supervisor = self.demo_supervisor_token.get_secret_value()
                minimum = self.reviewer_credential_minimum("supervisor", session_exchange=True)
                if not _valid_reviewer_credential(supervisor, minimum) or supervisor in (
                    planner,
                    support,
                ):
                    raise ValueError("DEMO_SUPERVISOR_TOKEN must be strong and distinct")


def _valid_reviewer_credential(token: str, minimum: int = 32) -> bool:
    return (
        minimum <= len(token) <= 512
        and token.isascii()
        and token.isprintable()
        and not any(char.isspace() for char in token)
    )


settings = Settings()
