"""Jetons échangés avec le serveur MCP : identité courte durée et approbation liée au contenu exact."""
import hashlib
import json
from datetime import datetime, timedelta, timezone

import jwt

from .config import Settings


def content_hash(equipment_id: str, title: str, description: str) -> str:
    raw = json.dumps([equipment_id, title, description], ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def _sign(s: Settings, audience: str, minutes: int, **claims) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return jwt.encode({**claims, "aud": audience, "exp": exp}, s.mcp_secret, algorithm="HS256")


def identity_token(s: Settings, username: str) -> str:
    return _sign(s, "identite", 2, sub=username)


def approval_token(s: Settings, username: str, draft_id: str, digest: str) -> str:
    """Émis uniquement après un clic d'approbation. draft_id sert de clé d'idempotence."""
    return _sign(s, "approbation", s.approval_minutes, sub=username, jti=draft_id, hash=digest)


def read_token(s: Settings, token: str, audience: str) -> dict | None:
    required = ["exp", "sub"] + (["jti", "hash"] if audience == "approbation" else [])
    try:
        return jwt.decode(token, s.mcp_secret, algorithms=["HS256"], audience=audience, options={"require": required})
    except jwt.PyJWTError:
        return None
