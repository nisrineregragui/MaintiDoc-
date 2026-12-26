import pytest

from maintidoc.approval import approval_token, content_hash, identity_token
from maintidoc.config import get_settings
from maintidoc.maintenance import MaintenanceService, Refused

T = ("POMPE-01", "Contrôler les paliers", "Bruit anormal signalé.")


@pytest.fixture
def svc(tmp_path):
    return MaintenanceService(get_settings(), tmp_path / "m.db")


def jeton(svc, user="alice", draft="d1", contenu=T):
    return approval_token(svc.s, user, draft, content_hash(*contenu))


def test_ticket_cree_une_seule_fois(svc):
    a, b = (svc.create_ticket("alice", *T, jeton(svc)) for _ in range(2))
    assert a["created"] and not b["created"] and a["id"] == b["id"] and len(svc.open_tickets("alice", "POMPE-01")) == 1


def test_refus_sans_approbation_valable(svc):
    mauvais = ["", "faux", identity_token(svc.s, "alice"), jeton(svc, user="sara"), jeton(svc, contenu=(T[0], T[1], "autre texte"))]
    for token in mauvais:
        with pytest.raises(Refused):
            svc.create_ticket("alice", *T, token)
    assert svc.open_tickets("alice", "POMPE-01") == []


def test_droits_par_equipement(svc):
    assert svc.history("alice", "POMPE-01") and svc.history("sara", "COMP-01")
    for user, eq in [("karim", "POMPE-01"), ("alice", "COMP-01"), (None, "POMPE-01"), ("alice", "POMPE-99")]:
        with pytest.raises(Refused):
            svc.history(user, eq)
    with pytest.raises(Refused):
        svc.create_ticket("karim", *T, jeton(svc, user="karim"))
