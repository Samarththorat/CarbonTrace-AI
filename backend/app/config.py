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

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def require_production_secret(self):
        if self.environment.lower() != "development" and (
            self.secret_key == "development-only-change-me" or len(self.secret_key) < 32
        ):
            raise ValueError("SECRET_KEY must be at least 32 characters outside development.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
