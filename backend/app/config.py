from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Get the backend directory (parent of app directory)
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    supabase_url: str
    supabase_key: str  # public anon key
    supabase_service_role_key: str  # secret: bypasses row-level security
    # Language model: DeepSeek is used first when its key is set, then Groq
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-flash"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_fallback_model: str = "qwen/qwen3.8-27b"
    core_api_key: str = ""
    openalex_api_key: str = ""
    frontend_url: str = "http://localhost:5173"

    @model_validator(mode="after")
    def _needs_a_language_model(self):
        if not (self.groq_api_key or self.deepseek_api_key):
            raise ValueError("Set GROQ_API_KEY or DEEPSEEK_API_KEY")
        return self


@lru_cache()
def get_settings() -> Settings:
    return Settings()
