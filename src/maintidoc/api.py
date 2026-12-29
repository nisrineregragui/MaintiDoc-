"""API FastAPI : identité, droits, quota, questions et affichage des pages citées."""
import hmac
import json
import logging
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from functools import lru_cache
from threading import Thread
from typing import Annotated, Literal

import pymupdf
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from . import auth
from .catalogue import PDF_DIR, Doc, Equipment, load_catalogue, load_equipment
from .config import ROOT, Settings, get_settings
from .links import Links
from .mcp_client import ToolRefused
from .plate import identify
from .rag import RagService
from .ranking import available, load
from .agent import Agent, DecisionError
from .schemas import AgentReply, AgentRequest, Answer, AskRequest, DecisionRequest, PhotoDescription
from .vision import MAX_BYTES, BadImage, open_photo, read_text
from .vlm import Busy, Empty, describe

log = logging.getLogger("maintidoc")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

@asynccontextmanager
async def lifespan(_: FastAPI):
    """Charge le reranker en arrière-plan : la première question n'attend pas (ou moins)."""
    name = get_settings().reranker
    if available(name):
        Thread(target=load, args=(name,), daemon=True).start()
    yield


app = FastAPI(title="MaintiDoc", version="0.1.0", lifespan=lifespan)
bearer = HTTPBearer(auto_error=False)
_calls: dict[str, deque] = defaultdict(deque)
_failed: dict[str, deque] = defaultdict(deque)

settings_dep = lru_cache(get_settings)


@lru_cache
def rag_dep() -> RagService:
    return RagService(settings_dep())


@lru_cache
def agent_dep() -> Agent:
    return Agent(settings_dep(), rag_dep())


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
        png, count = pdf[page - 1].get_pixmap(dpi=110).tobytes("png"), len(pdf)
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, no-store", "X-Page-Count": str(count)})


@app.get("/figures/{element_id}")
def figure_image(element_id: str, user: UserDep) -> Response:
    if not re.fullmatch(r"[A-Z]\d{2}_p\d{1,4}_f\d{1,3}", element_id):
        raise HTTPException(404, "Figure introuvable")
    allowed_doc(element_id.split("_")[0], user)
    path = ROOT / "data" / "figures" / f"{element_id}.png"
    if not path.is_file():
        raise HTTPException(404, "Figure introuvable")
    return Response(path.read_bytes(), media_type="image/png", headers={"Cache-Control": "private, no-store"})


def check_question(question: str, document_id: str | None, user: auth.User, s: Settings) -> None:
    """Contrôles communs aux questions avec ou sans photo : longueur, droits, puis quota."""
    if len(question) > s.max_question_chars:
        raise HTTPException(422, f"Question limitée à {s.max_question_chars} caractères")
    if document_id:
        allowed_doc(document_id, user)
    calls = _calls[user.username]
    if over_limit(calls, s.questions_per_hour, 3600):
        raise HTTPException(429, "Quota horaire atteint")
    calls.append(time.monotonic())


def light_quota(user: auth.User) -> None:
    """Lectures sans modèle de rédaction : quota séparé, plus large."""
    calls = _calls[f"lecture:{user.username}"]
    if over_limit(calls, 300, 3600):
        raise HTTPException(429, "Quota horaire atteint")
    calls.append(time.monotonic())


def answer(run, user: auth.User):
    try:
        full = run()
    except Exception as e:  # le détail reste hors de la réponse, sans contenu brut dans le journal
        log.error("echec_reponse user=%s type=%s", user.username, type(e).__name__)
        raise HTTPException(503, "Service de réponse indisponible ou trop lent") from e
    res = full.answer if isinstance(full, AgentReply) else full
    log.info("question user=%s status=%s citations=%d photo=%s duree=%.1fs", user.username, res.status,
             len(res.citations), res.photo is not None, res.trace.get("total_s", 0))
    return full


@app.post("/ask")
def ask(req: AskRequest, user: UserDep, s: SettingsDep, rag: Annotated[RagService, Depends(rag_dep)]) -> Answer:
    check_question(req.question, req.document_id, user, s)
    return answer(lambda: rag.ask(req.question, user.groups, req.document_id), user)


def received_photo(photo: UploadFile):
    try:
        return open_photo(photo.file.read(MAX_BYTES + 1))  # la photo n'est jamais écrite sur le disque
    except BadImage as e:
        raise HTTPException(422, str(e)) from e


@app.post("/ask-photo")
def ask_photo(user: UserDep, s: SettingsDep, rag: Annotated[RagService, Depends(rag_dep)],
              photo: Annotated[UploadFile, File()], question: Annotated[str, Form(min_length=3)],
              document_id: Annotated[str | None, Form()] = None) -> Answer:
    check_question(question, document_id, user, s)
    img = received_photo(photo)
    return answer(lambda: rag.ask_photo(question, img, user.groups, document_id), user)


@app.post("/plate")
def plate(user: UserDep, photo: Annotated[UploadFile, File()]) -> dict:
    """Texte et champs lus sur une plaque, avec les équipements autorisés qui correspondent."""
    light_quota(user)
    img = received_photo(photo)
    try:
        return identify(read_text(img), user.groups)
    except Exception as e:
        log.error("echec_plaque user=%s type=%s", user.username, type(e).__name__)
        raise HTTPException(503, "Lecture de la plaque indisponible") from e


class SearchRequest(BaseModel):
    question: str = Field(min_length=3)
    document_id: str | None = None


@app.post("/search")
def search(req: SearchRequest, user: UserDep, s: SettingsDep, rag: Annotated[RagService, Depends(rag_dep)]) -> list[dict]:
    """Passages des manuels, sans rédaction : l'utilisateur lit directement la source."""
    if len(req.question) > s.max_question_chars:
        raise HTTPException(422, f"Question limitée à {s.max_question_chars} caractères")
    if req.document_id:
        allowed_doc(req.document_id, user)
    light_quota(user)
    try:
        docs = rag.retrieve(req.question, user.groups, [req.document_id] if req.document_id else None, k=6)
    except Exception as e:
        log.error("echec_recherche user=%s type=%s", user.username, type(e).__name__)
        raise HTTPException(503, "Recherche indisponible") from e
    keys = ("document_id", "titre", "fabricant", "modele", "page", "element_id")
    return [{k: d.metadata[k] for k in keys} | {"text": d.page_content, "score": round(d.metadata["score"], 3)} for d in docs]


@app.get("/overview")
def overview(user: UserDep, s: SettingsDep) -> dict:
    """Bilan des scénarios déjà joués, versions utilisées et rôles de démonstration."""
    path = ROOT / "data" / "eval" / "scenarios_bilan.json"
    res = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    cats = {k: v for k, v in res.items() if "total" in v}
    return {"scenarios": cats, "reussis": sum(v["reussis"] for v in cats.values()), "total": sum(v["total"] for v in cats.values()),
            "modeles": {"Rédaction": s.llm_model, "Vision": s.vlm_model, "Vecteurs": s.embed_model, "Reranker": s.reranker},
            "roles": [u.model_dump() for u in auth.USERS.values()] if "responsables" in user.groups else [user.model_dump()]}


@app.post("/describe-photo")
def describe_photo(user: UserDep, s: SettingsDep, photo: Annotated[UploadFile, File()]) -> PhotoDescription:
    """Description par le modèle de vision : information affichée, sans effet sur les droits, la recherche ou les tickets."""
    check_question("", None, user, s)
    img = received_photo(photo)
    try:
        res = describe(img, s)
    except Empty as e:
        raise HTTPException(422, "L'image est vide ou trop sombre pour être décrite") from e
    except Busy as e:
        raise HTTPException(429, "Une description est déjà en cours, réessayez dans une minute") from e
    except Exception as e:
        log.error("echec_vision user=%s type=%s", user.username, type(e).__name__)
        raise HTTPException(503, "Modèle de vision indisponible ou trop lent") from e
    log.info("description user=%s duree=%.1fs", user.username, res.trace["total_s"])
    return res


AgentDep = Annotated[Agent, Depends(agent_dep)]


@app.get("/equipment")
def equipment(user: UserDep) -> list[Equipment]:
    return [e for e in load_equipment().values() if e.visible_to(user.groups)]


@app.post("/agent/ask")
def agent_ask(req: AgentRequest, user: UserDep, s: SettingsDep, agent: AgentDep) -> AgentReply:
    check_question(req.question, None, user, s)
    return answer(lambda: agent.ask(req.question, user.username, req.equipment_id), user)


@app.post("/agent/ask-photo")
def agent_photo(user: UserDep, s: SettingsDep, agent: AgentDep, photo: Annotated[UploadFile, File()],
                question: Annotated[str, Form(min_length=3)], equipment_id: Annotated[str | None, Form()] = None) -> AgentReply:
    check_question(question, None, user, s)
    img = received_photo(photo)

    def run() -> AgentReply:
        reply = agent.ask(question, user.username, equipment_id, read_text(img))
        if not reply.equipment_id and not reply.answer.citations:  # équipement non établi : figures proches et précision
            reply.answer = agent.rag.ask_photo(question, img, user.groups)
        return reply
    return answer(run, user)


@app.post("/agent/{thread_id}/decision")
def agent_decision(thread_id: str, req: DecisionRequest, user: UserDep, agent: AgentDep) -> AgentReply:
    """Seul point d'entrée capable d'approuver : il exige l'empreinte du brouillon affiché."""
    try:
        reply = agent.decide(thread_id, user.username, req.approved, req.digest)
    except DecisionError as e:
        raise HTTPException(409, str(e)) from e
    except Exception as e:
        log.error("echec_decision user=%s type=%s", user.username, type(e).__name__)
        raise HTTPException(503, "Service de maintenance indisponible") from e
    log.info("decision user=%s approuve=%s ticket=%s", user.username, req.approved, (reply.ticket or {}).get("id"))
    return reply


@app.get("/equipment/{equipment_id}/{kind}")
def equipment_records(equipment_id: str, kind: Literal["history", "tickets"], user: UserDep, agent: AgentDep) -> list[dict]:
    tool = "get_equipment_history" if kind == "history" else "get_open_tickets"
    try:
        return agent.tools.call(user.username, tool, equipment_id=equipment_id)["items"]
    except ToolRefused as e:
        raise HTTPException(404, "Équipement introuvable") from e
    except Exception as e:
        raise HTTPException(503, "Service de maintenance indisponible") from e


# --- Discord : le bot prouve son identité par un secret, l'utilisateur par un code obtenu une fois connecté ---
@lru_cache
def links_dep() -> Links:
    return Links(ROOT / "data" / "links.db")


LinksDep = Annotated[Links, Depends(links_dep)]


def bot_only(s: SettingsDep, x_bot_secret: Annotated[str, Header()] = "") -> None:
    if not hmac.compare_digest(x_bot_secret.encode(), s.bot_secret.encode()):
        raise HTTPException(401, "Accès refusé")


class LinkRequest(BaseModel):
    chat_id: int
    code: str = ""


@app.post("/chat/code")
def chat_code(user: UserDep, links: LinksDep) -> dict:
    return {"code": links.new_code(user.username), "minutes": 10}


@app.post("/chat/link", dependencies=[Depends(bot_only)])
def chat_link(req: LinkRequest, links: LinksDep) -> dict:
    failed = _failed[f"chat:{req.chat_id}"]
    if over_limit(failed, 5, 600):
        raise HTTPException(429, "Trop d'essais")
    username = links.link(req.chat_id, req.code)
    if not username:
        failed.append(time.monotonic())
        raise HTTPException(403, "Code refusé")
    return {"username": username}


@app.post("/chat/session", dependencies=[Depends(bot_only)])
def chat_session(req: LinkRequest, links: LinksDep, s: SettingsDep) -> dict:
    username = links.user(req.chat_id)
    if username not in auth.USERS:
        raise HTTPException(404, "Compte non lié")
    return {"access_token": auth.session_token(username, s, 5)}


# Interface React, si elle a été construite (npm run build dans web/). Déclarée en dernier : les routes de l'API passent avant.
if (ROOT / "web" / "dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "web" / "dist", html=True), name="web")
