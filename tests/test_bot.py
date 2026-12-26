import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from maintidoc import api, bot
from maintidoc.links import Links
from test_access import auth
from test_agent import agent, ouverts  # noqa: F401

SECRET = {"X-Bot-Secret": "secret-bot-de-test-0123456789abcdef-xyz"}


@pytest.fixture
def web(agent, tmp_path, monkeypatch):
    links = Links(tmp_path / "l.db")
    api._calls.clear(), api._failed.clear()
    api.app.dependency_overrides |= {api.agent_dep: lambda: agent, api.links_dep: lambda: links}
    real = httpx.AsyncClient
    monkeypatch.setattr(bot.httpx, "AsyncClient", lambda **kw: real(transport=httpx.ASGITransport(api.app), base_url="http://t"))
    yield TestClient(api.app)
    api.app.dependency_overrides.clear()


def run(work):
    """Texte que verrait l'utilisateur, refus de l'API compris."""
    try:
        return asyncio.run(work)
    except bot.ApiError as e:
        return str(e)


def lier(web, core, uid, user):
    return run(core.start(uid, web.post("/chat/code", headers=auth(web, user)).json()["code"]))


def test_parcours_discord(web, agent):
    c = bot.Core()
    assert "non lié" in run(c.ask(1, "Bonjour")) and "refusé" in run(c.start(1, "MAUVAIS1"))
    assert "alice" in lier(web, c, 1, "alice")
    assert "BROUILLON" in run(c.create_ticket(1, "pompe-01", "bruit anormal")) and not ouverts(agent)
    assert "Aucun brouillon" in run(c.decide(2, True))  # une autre personne ne peut pas approuver
    assert "créé" in run(c.decide(1, True)) and len(ouverts(agent)) == 1
    assert "Aucun brouillon" in run(c.decide(1, True)) and len(ouverts(agent)) == 1


def test_ancien_bouton_et_annulation(web, agent):
    c = bot.Core()
    lier(web, c, 2, "alice")
    run(c.create_ticket(2, "POMPE-02", "fuite"))
    assert "Aucun brouillon" in run(c.decide(2, True, "0" * 32))
    assert "annulé" in run(c.decide(2, False, c.drafts[2][0])) and not ouverts(agent, eq="POMPE-02")


def test_code_unique_secret_du_bot_et_droits(web):
    code = web.post("/chat/code", headers=auth(web, "karim")).json()["code"]
    lien = lambda uid, h: web.post("/chat/link", json={"chat_id": uid, "code": code}, headers=h).status_code
    assert lien(3, {}) == 401 and lien(3, SECRET) == 200 and lien(4, SECRET) == 403
    assert web.post("/chat/session", json={"chat_id": 3}).status_code == 401
    assert web.get("/equipment/POMPE-01/history", headers=auth(web, "karim")).status_code == 404


def test_commandes_discord_et_longs_messages():
    names = {c.name for c in bot.build().tree.get_commands()}
    assert names == {"start", "ask", "analyze", "describe", "history", "tickets", "create_ticket", "approve", "cancel"}
    assert all(len(p) <= 2000 for p in bot.split("x" * 5000))
