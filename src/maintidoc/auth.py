"""Comptes de démonstration fictifs et jetons JWT. Les droits viennent du serveur, pas du jeton."""
import hmac
from datetime import datetime, timedelta, timezone

import jwt
from pydantic import BaseModel

from .config import Settings


class User(BaseModel):
    username: str
    groups: list[str]


USERS = {
    "alice": User(username="alice", groups=["tech_pompes"]),
    "karim": User(username="karim", groups=["tech_compresseurs"]),
    "sara": User(username="sara", groups=["responsables"]),
}


def login(username: str, password: str, s: Settings) -> str | None:
    ok = hmac.compare_digest(password.encode(), s.demo_password.encode())
    if not ok or username not in USERS:
        return None
    return session_token(username, s, s.token_minutes)


def session_token(username: str, s: Settings, minutes: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return jwt.encode({"sub": username, "exp": exp}, s.jwt_secret, algorithm="HS256")


def user_from_token(token: str, s: Settings) -> User | None:
    try:
        data = jwt.decode(token, s.jwt_secret, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None
    return USERS.get(data["sub"])
