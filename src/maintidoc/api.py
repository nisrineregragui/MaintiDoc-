"""API FastAPI : identité, droits, quota, questions et affichage des pages citées."""
import logging
import time
from collections import defaultdict, deque
from functools import lru_cache
from typing import Annotated

import pymupdf
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from . import auth
from .catalogue import PDF_DIR, Doc, load_catalogue
from .config import Settings, get_settings
from .rag import RagService
from .schemas import Answer, AskRequest

log = logging.getLogger("maintidoc")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

app = FastAPI(title="MaintiDoc", version="0.1.0")
bearer = HTTPBearer(auto_error=False)
_calls: dict[str, deque] = defaultdict(deque)
_failed: dict[str, deque] = defaultdict(deque)

settings_dep = lru_cache(get_settings)


@lru_cache
def rag_dep() -> RagService:
    return RagService(settings_dep())


SettingsDep = Annotated[Settings, Depends(settings_dep)]


def over_limit(bucket: deque, limit: int, window_s: int) -> bool:
    now = time.monotonic()
    while bucket and now - bucket[0] > window_s:
        bucket.popleft()
    return len(bucket) >= limit


def current_user(s: SettingsDep, cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> auth.User:
    user = auth.user_from_token(cred.credentials, s) if cred else None
    if user is None:
        raise HTTPException(401, "Connexion requise")
    return user


UserDep = Annotated[auth.User, Depends(current_user)]


def allowed_doc(document_id: str, user: auth.User) -> Doc:
    doc = load_catalogue().get(document_id)
    if doc is None or not doc.visible_to(user.groups):
        log.warning("acces_refuse user=%s", user.username)
        raise HTTPException(404, "Document introuvable")  # même réponse : ne révèle pas son existence
    return doc


class LoginRequest(BaseModel):
    username: str
    password: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/login")
def login(req: LoginRequest, s: SettingsDep) -> dict:
    failed = _failed[req.username if req.username in auth.USERS else "?"]
    if over_limit(failed, 10, 300):
        raise HTTPException(429, "Trop d'essais, réessayez plus tard")
    token = auth.login(req.username, req.password, s)
    if token is None:
        failed.append(time.monotonic())
        raise HTTPException(401, "Identifiants incorrects")
    return {"access_token": token, "token_type": "bearer", "groups": auth.USERS[req.username].groups}


@app.get("/documents")
def documents(user: UserDep) -> list[Doc]:
    return [d for d in load_catalogue().values() if d.visible_to(user.groups)]


@app.get("/documents/{document_id}/pages/{page}")
def page_image(document_id: str, page: int, user: UserDep) -> Response:
    allowed_doc(document_id, user)
    with pymupdf.open(PDF_DIR / f"{document_id}.pdf") as pdf:
        if not 1 <= page <= len(pdf):
            raise HTTPException(404, "Page introuvable")
        png = pdf[page - 1].get_pixmap(dpi=110).tobytes("png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@app.post("/ask")
def ask(req: AskRequest, user: UserDep, s: SettingsDep, rag: Annotated[RagService, Depends(rag_dep)]) -> Answer:
    if len(req.question) > s.max_question_chars:
        raise HTTPException(422, f"Question limitée à {s.max_question_chars} caractères")
    if req.document_id:
        allowed_doc(req.document_id, user)
    calls = _calls[user.username]
    if over_limit(calls, s.questions_per_hour, 3600):
        raise HTTPException(429, "Quota horaire atteint")
    calls.append(time.monotonic())
    try:
        res = rag.ask(req.question, user.groups, req.document_id)
    except Exception as e:  # le détail reste hors de la réponse, sans contenu brut dans le journal
        log.error("echec_reponse user=%s type=%s", user.username, type(e).__name__)
        raise HTTPException(503, "Service de réponse indisponible ou trop lent") from e
    log.info("question user=%s status=%s citations=%d duree=%.1fs", user.username, res.status,
             len(res.citations), res.trace.get("total_s", 0))
    return res
