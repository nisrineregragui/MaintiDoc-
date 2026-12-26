import pytest

from maintidoc.agent import Agent, DecisionError
from maintidoc.config import get_settings
from maintidoc.maintenance import MaintenanceService, Refused
from maintidoc.mcp_client import ToolRefused
from maintidoc.schemas import Answer


class FakeRag:
    def ask(self, question, groups, document_id=None, document_ids=None):
        self.ids = document_ids
        return Answer(status="answered", answer="Contrôler le lubrifiant.")


class LocalTools:
    """Même service que le serveur MCP, sans réseau."""
    def __init__(self, svc):
        self.svc, self.down = svc, False

    def call(self, user, name, **a):
        if self.down:
            raise ConnectionError
        try:
            if name == "create_ticket":
                return self.svc.create_ticket(user, a["equipment_id"], a["title"], a["description"], a["approval_token"])
            return {"items": (self.svc.history if "history" in name else self.svc.open_tickets)(user, a["equipment_id"])}
        except Refused as e:
            raise ToolRefused(str(e))


@pytest.fixture
def agent(tmp_path):
    s = get_settings()
    return Agent(s, FakeRag(), LocalTools(MaintenanceService(s, tmp_path / "m.db")), tmp_path / "a.db")


def ouverts(agent, user="alice", eq="POMPE-01"):
    return agent.tools.svc.open_tickets(user, eq)


def test_rien_sans_approbation_puis_un_seul_ticket(agent):
    r = agent.ask("La POMPE-01 fait un bruit anormal", "alice")
    assert r.awaiting_approval and r.draft and r.history and agent.rag.ids == ["P12"] and not ouverts(agent)
    a = agent.decide(r.thread_id, "alice", True, r.draft.digest)
    b = agent.decide(r.thread_id, "alice", True, r.draft.digest)
    assert a.ticket and a.ticket["id"] == b.ticket["id"] and len(ouverts(agent)) == 1


def test_annulation(agent):
    r = agent.ask("Crée un ticket pour POMPE-01", "alice")
    assert "annulé" in agent.decide(r.thread_id, "alice", False, "").message
    agent.decide(r.thread_id, "alice", True, r.draft.digest)
    assert not ouverts(agent)


def test_decision_d_un_autre_ou_contenu_modifie(agent):
    r = agent.ask("Ticket pour POMPE-01 : fuite", "alice")
    for user, digest in [("sara", r.draft.digest), ("alice", "0" * 64), ("alice", "")]:
        with pytest.raises(DecisionError):
            agent.decide(r.thread_id, user, True, digest)
    assert not ouverts(agent)


def test_acces_interdit_question_simple_et_precision(agent):
    r = agent.ask("Fuite sur COMP-01, crée un ticket", "alice")
    assert "accès refusé" in r.answer.answer and not r.history and not r.awaiting_approval
    assert not agent.ask("Quel intervalle de graissage pour POMPE-01 ?", "alice").awaiting_approval
    assert agent.ask("Crée un ticket", "alice").answer.status == "needs_clarification"


def test_service_de_maintenance_en_panne(agent):
    agent.tools.down = True
    r = agent.ask("Fuite sur POMPE-01", "alice")
    assert r.answer.status == "answered" and r.notes and not r.awaiting_approval
