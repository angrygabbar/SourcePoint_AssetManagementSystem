from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "SourcePoint Asset Management"
    environment: str = "development"
    database_url: str = "postgresql+psycopg://asset:asset@localhost:5433/asset_management"
    asset_management_sso_secret: SecretStr = Field(default=SecretStr(""))
    jwt_issuer: str = "sourcepoint"
    jwt_audience: str = "asset-management"
    tenant_id: str = "sourcepoint"
    cors_origins: str = ""
    log_level: str = "INFO"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = Field(default=SecretStr(""))
    smtp_from_email: str = ""
    smtp_from_name: str = "Source Point"
    smtp_use_tls: bool = True
    brevo_api_key: SecretStr = Field(default=SecretStr(""))
    public_base_url: str = ""
    outbox_poll_seconds: int = 3

    @property
    def parsed_cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
