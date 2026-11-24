from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    database_url: str
    google_api_key: str
    allowed_origins: str = "http://localhost:5173"
    embedding_model: str = "gemini-embedding-001"
    gemini_vision_model: str = "gemini-3.8-flash"
    chat_model: str = "gemini-3.6-flash"
    chat_fallback_model: str = "gemini-flash-latest"
    #chat_model: str = "gemini-3.8-flash"
    #chat_fallback_model: str = "gemini-3.7-flash"
    embedding_dimensions: int = 768


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()