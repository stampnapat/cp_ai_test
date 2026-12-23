from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://demo:demo@localhost:5432/meetings"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"


settings = Settings()
