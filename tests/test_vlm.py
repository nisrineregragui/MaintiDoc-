import io
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from maintidoc import api, vlm
from maintidoc.config import get_settings
from test_photo import auth

BON = {"objet": "Une pompe.", "observations": ["Carter bleu"], "anomalies": [], "incertitudes": ["Modèle non lisible"]}


@pytest.fixture
def ollama(monkeypatch):
    """Faux serveur de modèle : garde la dernière demande et renvoie le contenu choisi."""
    box = {"content": json.dumps(BON)}

    def post(url, json, timeout):
        box["sent"] = json
        return httpx.Response(200, json={"message": {"content": box["content"]}}, request=httpx.Request("POST", url))
    monkeypatch.setattr(vlm.httpx, "post", post)
    return box


def photo(size=(400, 300)) -> Image.Image:
    im = Image.new("RGB", size, (90, 90, 90))
    im.paste((230, 230, 230), (0, 0, size[0] // 2, size[1]))
    return im


def fichier(im: Image.Image | None = None) -> bytes:
    buf = io.BytesIO()
    (im or photo()).save(buf, "JPEG")
    return buf.getvalue()


def test_jamais_la_carte_graphique(ollama):
    d = vlm.describe(photo((1600, 900)), get_settings())
    assert ollama["sent"]["options"]["num_gpu"] == 0 and d.objet == "Une pompe." and "vérifier" in d.warning


def test_reponse_mal_formee_puis_nouvel_essai(ollama):
    ollama["content"] = '{"objet": "coupé'
    with pytest.raises(ValueError):
        vlm.describe(photo(), get_settings())
    ollama["content"] = json.dumps(BON)
    assert vlm.describe(photo(), get_settings()).observations  # le verrou est bien rendu


def test_route_connexion_fichier_et_occupation(ollama):
    c = TestClient(api.app)
    envoi = lambda data, h: c.post("/describe-photo", headers=h, files={"photo": ("a.jpg", data)})
    assert envoi(fichier(), {}).status_code == 401
    h = auth(c, "alice")
    assert envoi(b"faux", h).status_code == 422 and envoi(fichier(), h).json()["objet"] == "Une pompe."
    assert envoi(fichier(Image.new("RGB", (400, 300))), h).status_code == 422
    with vlm._lock:
        assert envoi(fichier(), h).status_code == 429


def test_image_vide_refusee_sans_appeler_le_modele(ollama):
    with pytest.raises(vlm.Empty):
        vlm.describe(Image.new("RGB", (400, 300), (120, 120, 120)), get_settings())
    assert "sent" not in ollama
