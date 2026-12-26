from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_prefix="MAINTIDOC_", extra="ignore")

    jwt_secret: str = Field(min_length=32)
    demo_password: str = Field(min_length=12)
    token_minutes: int = 60

    qdrant_url: str = "http://127.0.0.1:6333"
    ollama_url: str = "http://127.0.0.1:11434"
    collection: str = "maintidoc_text_v1"
    embed_model: str = "bge-m3"
    llm_model: str = "qwen2.5vl:3b"

    chunk_chars: int = 1200
    chunk_overlap: int = 150
    top_k: int = 5
    min_score: float = 0.45
    context_tokens: int = 4096
    answer_tokens: int = 500
    llm_timeout_s: int = 60
    max_question_chars: int = 1000
    questions_per_hour: int = 60

    api_url: str = "http://127.0.0.1:8000"


def get_settings() -> Settings:
    return Settings()
