"""Crée .env avec des secrets aléatoires, sans écraser un fichier existant."""
import secrets
from pathlib import Path

env = Path(__file__).resolve().parents[1] / ".env"
if env.exists():
    print(".env existe deja, rien n'est modifie")
else:
    env.write_text(f"MAINTIDOC_JWT_SECRET={secrets.token_urlsafe(48)}\nMAINTIDOC_MCP_SECRET={secrets.token_urlsafe(48)}\nMAINTIDOC_BOT_SECRET={secrets.token_urlsafe(48)}\nMAINTIDOC_DEMO_PASSWORD={secrets.token_urlsafe(12)}\n", encoding="utf-8")
    print(".env cree")
