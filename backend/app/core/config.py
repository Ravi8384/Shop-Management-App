from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Electrical Shop"
    database_url: str = "postgresql+psycopg://shop:shop@localhost:5432/electrical_shop"
    jwt_secret: str = "dev-only-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    cors_origins: str = "http://localhost:5173"
    # Level for the app's own log lines (app.db, app.auth, ...). DEBUG, INFO, WARNING or ERROR.
    log_level: str = "INFO"
    # Used only by `python -m app.seed` to create the first administrator. Change before seeding.
    admin_email: str = "admin@shop.local"
    admin_password: str = "ChangeMe@123"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
