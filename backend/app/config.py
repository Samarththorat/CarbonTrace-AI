from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CarbonTrace AI"
    environment: str = "development"
    secret_key: str = "development-only-change-me"
    access_token_expire_minutes: int = 480
    cors_origins: str = "http://localhost:5173"
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "carbontrace"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_data_sharing_enabled: bool = False
    max_upload_size_bytes: int = 8 * 1024 * 1024
    max_import_rows: int = 100000
    agent_stale_after_seconds: int = 300
    rate_limit_auth_per_minute: int = 60
    rate_limit_upload_per_minute: int = 20
    rate_limit_agent_per_minute: int = 600

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def require_production_secret(self):
        environment = self.environment.lower()
        if environment == "development":
            return self
        if self.secret_key == "development-only-change-me" or len(self.secret_key) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters outside development.")
        if not self.mongodb_uri or "localhost" in self.mongodb_uri.lower():
            raise ValueError("Production requires an explicitly configured persistent MongoDB URI.")
        if "*" in self.cors_origins:
            raise ValueError("Production CORS_ORIGINS must not contain wildcard origins.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
