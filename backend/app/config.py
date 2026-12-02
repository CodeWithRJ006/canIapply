from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/caniapply"
    )
    LLM_PROVIDER: Literal["gemini", "fake"] = Field(default="fake")
    LLM_MODEL: str = Field(default="gemini-3.5-flash-lite")
    GEMINI_API_KEY: str | None = Field(default=None)
    LLM_RPM: int = Field(default=10)
    LLM_DAILY_CAP: int = Field(default=500)
    EMBEDDER: Literal["fastembed", "fake"] = Field(default="fake")
    CORS_ORIGINS: list[str] = Field(default=["http://localhost:5173", "http://127.0.0.1:5173"])
    TRUSTED_PROXY_HOPS: int = Field(default=0)
    GIT_SHA: str = Field(default="dev")


settings = Settings()
