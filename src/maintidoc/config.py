from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_prefix="MAINTIDOC_", extra="ignore")

    jwt_secret: str = Field(min_length=32)
    demo_password: str = Field(min_length=12)
    token_minutes: int = 60
    mcp_secret: str = Field(min_length=32)  # partagé entre l'API et le serveur MCP seulement
    mcp_url: str = "http://127.0.0.1:8100/mcp"
    mcp_host: str = "127.0.0.1"
    mcp_port: int = 8100
    approval_minutes: int = 15
    maintenance_db: Path = ROOT / "data" / "maintenance.db"
    bot_secret: str = Field(min_length=32)  # partagé entre l'API et le bot seulement
    discord_token: str = ""

    qdrant_url: str = "http://127.0.0.1:6333"
    ollama_url: str = "http://127.0.0.1:11434"
    collection: str = "maintidoc_text_v1"
    figures_collection: str = "maintidoc_figures_v1"
    embed_model: str = "bge-m3"
    llm_model: str = "qwen2.5:1.5b"
    vlm_model: str = "qwen2.5vl:3b"
    vlm_timeout_s: int = 240
    vlm_side: int = 560  # grand côté de l'image envoyée au modèle de vision ; plus grand = plus lent
    gpu_layers: int = 0  # 0 = processeur seul ; le GPU a fait planter la machine de développement

    chunk_chars: int = 1200
    chunk_overlap: int = 150
    top_k: int = 4
    reranker: str = "reranker-adapte"  # dossier de data/models ; vide = ordre de la recherche vectorielle
    rerank_candidates: int = 20
    min_score: float = 0.45
    context_tokens: int = 4096
    answer_tokens: int = 350
    llm_timeout_s: int = 60
    max_question_chars: int = 1000
    questions_per_hour: int = 60

    api_url: str = "http://127.0.0.1:8000"


def get_settings() -> Settings:
    return Settings()
