from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from maintidoc import api
from maintidoc.catalogue import load_catalogue, named_documents
from maintidoc.schemas import Answer
from maintidoc.store import access_filter

PWD = "motdepasse-de-test"


class FakeRag:
    def __init__(self):
        self.calls = []

    def ask(self, question, groups, document_id=None):
        self.calls.append((groups, document_id))
        return Answer(status="insufficient_sources", answer="rien")


@pytest.fixture
def rag():
    fake = FakeRag()
    api.app.dependency_overrides[api.rag_dep] = lambda: fake
    api._calls.clear()
    api._failed.clear()
    yield fake
    api.app.dependency_overrides.clear()


@pytest.fixture
def client(rag):
    return TestClient(api.app)


def auth(client, user):
    r = client.post("/login", json={"username": user, "password": PWD})
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def test_sans_jeton_refuse(client):
    assert client.get("/documents").status_code == 401
    assert client.post("/ask", json={"question": "bonjour"}).status_code == 401
    assert client.get("/documents/P03/pages/1").status_code == 401


def test_mauvais_mot_de_passe_et_compte_inconnu(client):
    for u in ("alice", "inconnu"):
        assert client.post("/login", json={"username": u, "password": "faux"}).status_code == 401


def test_blocage_apres_dix_echecs(client):
    for _ in range(10):
        client.post("/login", json={"username": "alice", "password": "faux"})
    assert client.post("/login", json={"username": "alice", "password": PWD}).status_code == 429


@pytest.mark.parametrize("secret,delta", [("x" * 40, 5), ("secret-de-test-uniquement-0123456789abcdef", -5)])
def test_jeton_falsifie_ou_expire(client, secret, delta):
    t = jwt.encode({"sub": "sara", "exp": datetime.now(timezone.utc) + timedelta(minutes=delta)}, secret, algorithm="HS256")
    assert client.get("/documents", headers={"Authorization": f"Bearer {t}"}).status_code == 401


def test_chaque_groupe_voit_sa_famille(client):
    fam = lambda u: {d["famille"] for d in client.get("/documents", headers=auth(client, u)).json()}
    assert fam("alice") == {"pompe"} and fam("karim") == {"compresseur"} and fam("sara") == {"pompe", "compresseur"}


def test_question_et_page_sur_document_interdit(client, rag):
    h = auth(client, "alice")
    assert client.post("/ask", json={"question": "voyant ?", "document_id": "C03"}, headers=h).status_code == 404
    assert client.get("/documents/C03/pages/1", headers=h).status_code == 404
    assert client.get("/documents/ZZZ/pages/1", headers=h).status_code == 404
    assert rag.calls == []


def test_groupes_viennent_du_serveur(client, rag):
    client.post("/ask", json={"question": "voyant ?", "groups": ["responsables"]}, headers=auth(client, "alice"))
    assert rag.calls == [(["tech_pompes"], None)]


def test_question_trop_longue_et_quota(client, monkeypatch):
    h = auth(client, "alice")
    assert client.post("/ask", json={"question": "a" * 1001}, headers=h).status_code == 422
    codes = [client.post("/ask", json={"question": "voyant ?"}, headers=h).status_code for _ in range(61)]
    assert codes[:60] == [200] * 60 and codes[60] == 429


def test_filtre_exige_un_groupe():
    with pytest.raises(PermissionError):
        access_filter([])


def test_catalogue_complet():
    docs = load_catalogue().values()
    assert len(docs) == 40 and all(d.groups for d in docs)


@pytest.mark.parametrize("question,attendu", [
    ("Graissage des paliers de la CombiPrime H ?", ["P04"]),
    ("Graisse de l'Etanorm-RX ?", ["P12"]), ("Débit de l'etanorm r ?", ["P15"]),
    ("Arrêt du compresseur LS90 ?", ["C04"]), ("Bâche du 1600H ?", ["C05", "C06"]),
    ("Pompe MCV(S) ?", ["P06"]), ("Filtre du compresseur à vis ?", []), ("Fuite sur une pompe Etanorm ?", []),
    ("Alarme du contrôleur STS ?", ["C03"]), ("Pompe Wilo bruyante ?", []),
])
def test_equipement_nomme(question, attendu):
    assert named_documents(question) == attendu
