from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    REDIS_URL: str
    OPENAI_API_KEY: str
    OPENAI_MODEL: str = "gpt-4o"
    OPENAI_BASE_URL: str | None = None
    WEBHOOK_SECRET: str
    HOT_THRESHOLD: float = 70.0
    WARM_THRESHOLD: float = 40.0
    MOCK_CRM_INTERNAL_URL: str = "http://localhost:8000/api/v1/mock-crm/ingest"

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
