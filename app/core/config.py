from typing import Literal

from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Database
    DB_USER: str
    DB_PASSWORD: str
    DB_HOST: str
    DB_PORT: int
    DB_NAME: str
    DB_ECHO: bool = False  # Log every SQL statement (dev only)

    # AI provider: any OpenAI-compatible API (Gemini by default, or a local
    # Ollama at http://localhost:11434/v1/). The key is optional so the app
    # starts without one: a local provider needs none, and with a cloud
    # provider the AI routes answer 502 until a key is set.
    AI_API_KEY: str | None = None
    AI_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    AI_MODEL: str = "gemini-2.5-flash"
    # How much the model "thinks" before answering, for models that do
    # (sent as `reasoning_effort`). Unset: the provider's default. "none"
    # makes a local model such as gemma4 several times faster.
    AI_REASONING_EFFORT: Literal["none", "low", "medium", "high"] | None = None
    # Per-user limit for the AI endpoints (in-memory, per worker process)
    AI_RATE_LIMIT_REQUESTS: int = 10
    AI_RATE_LIMIT_WINDOW_SECONDS: int = 60
    # Registers POST /api/ai/test-prompt (free-form prompt). Dev only.
    AI_TEST_PROMPT_ENABLED: bool = False

    # Max request body size for submitting a form response
    SUBMISSION_MAX_BYTES: int = 64 * 1024

    # JWT Authentication
    # Required — no default. Generate with:
    #   python -c "import secrets; print(secrets.token_urlsafe(32))"
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # App settings
    RUN_SEED: bool = False
    CLEAR_DATA: bool = False

    @computed_field
    @property
    def DATABASE_URL(self) -> str:
        return f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",  # Ignore extra fields from .env
    )


settings = Settings()
