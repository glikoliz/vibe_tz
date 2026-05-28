from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


class Settings(BaseSettings):
    # App Settings
    APP_NAME: str = "AI GEO News Monitor"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    DEBUG: bool = True

    # Database Settings
    DATABASE_URL: str = "sqlite:///./monitoring.db"

    # LLM Settings
    # Supported: mock, openai, gemini, openrouter
    LLM_PROVIDER: str = "mock"
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_MODEL_CLASSIFY: str = "gpt-4o-mini"
    OPENAI_MODEL_CREATIVE: str = "gpt-4o"

    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-1.5-flash"

    OPENROUTER_API_KEY: Optional[str] = None
    OPENROUTER_MODEL: str = "meta-llama/llama-3.1-8b-instruct:free"

    # Ollama Settings (Local LLM)
    OLLAMA_BASE_URL: str = "http://localhost:11434/v1"
    OLLAMA_MODEL: str = "llama3"

    # GNews API
    GNEWS_API_KEY: Optional[str] = None
    NEWSAPI_API_KEY: Optional[str] = None

    # Telegram Settings
    TELEGRAM_BOT_TOKEN: Optional[str] = None
    TELEGRAM_CHAT_ID: Optional[str] = None

    # Airtable Settings
    AIRTABLE_PAT: Optional[str] = None
    AIRTABLE_BASE_ID: Optional[str] = None

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )


settings = Settings()
