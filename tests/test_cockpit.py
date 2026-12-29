from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from maintidoc import api
from maintidoc.plate import identify, read_fields
from test_access import auth
from test_photo import fichier

PLAQUE = "KSB\nType ETANORM-RX 150-400\nNo. 9971234567 / 100\nQ 280 m3/h H 45 m\nn 1450 1/min 2019"


def test_champs_de_la_plaque_sans_invention():
    lu = {f["label"]: f["value"] for f in read_fields(PLAQUE)}
    assert lu["Marque"] == "KSB" and lu["Débit (Q)"] == "280 m3/h" and lu["Hauteur (H)"] == "45 m" and lu["Vitesse (n)"] == "1450 1/min"
    colle = {f["label"]: f["value"] for f in read_fields("Q280m3/hH45m")}  # l'OCR colle parfois les mots
    assert colle == {"Débit (Q)": "280m3/h", "Hauteur (H)": "45m"}
    assert read_fields("texte sans rapport") == []


def test_equipement_interdit_non_revele():
    assert identify(PLAQUE, ["tech_pompes"])["equipment_ids"] == ["POMPE-01"]
    r = identify(PLAQUE, ["tech_compresseurs"])
    assert r["equipment_ids"] == [] and r["document_ids"] == []


@pytest.fixture
def client(monkeypatch):
    api._calls.clear()
    monkeypatch.setattr(api, "read_text", lambda img: PLAQUE)
    api.app.dependency_overrides[api.rag_dep] = lambda: SimpleNamespace(retrieve=lambda *a, **k: [])
    yield TestClient(api.app)
    api.app.dependency_overrides.clear()


def test_routes_du_cockpit(client):
    for method, path in (("post", "/plate"), ("post", "/search"), ("get", "/overview")):
        assert getattr(client, method)(path).status_code == 401
    h = auth(client, "alice")
    assert client.post("/plate", headers=h, files={"photo": ("a.jpg", fichier())}).json()["equipment_ids"] == ["POMPE-01"]
    assert client.post("/search", headers=h, json={"question": "graisse ?", "document_id": "C04"}).status_code == 404
    assert client.post("/search", headers=h, json={"question": "graisse ?"}).json() == []
    assert [r["username"] for r in client.get("/overview", headers=h).json()["roles"]] == ["alice"]
    assert len(client.get("/overview", headers=auth(client, "sara")).json()["roles"]) == 3
