"""Agent LangGraph : analyse, recherche, historique, brouillon, approbation humaine, création du ticket.

Les transitions sont fixées par le code : le modèle de langage rédige la réponse documentaire, mais ne choisit
ni les outils, ni les droits, ni la création d'un ticket."""
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .approval import approval_token, content_hash
from .auth import USERS
from .catalogue import load_equipment, named_documents, named_equipment
from .config import ROOT, Settings
from .mcp_client import MaintenanceClient, ToolRefused
from .schemas import AgentReply, Answer, TicketDraft

TICKET = re.compile(r"\bticket\b|\bintervention\b|\bsignale[rz]?\b|demande de travaux", re.I)
SYMPTOM = re.compile(r"\bfuites?\b|\bfuit\b|bruit|vibr|panne|surchauff|\bchauffe|odeur|ne démarre|ne demarre|s'arr[êe]te|\balarme\b|anormal|cass[ée]", re.I)


class State(TypedDict, total=False):
    question: str
    username: str
    photo_text: str
    equipment_id: str | None
    wants_ticket: bool
    answer: dict
    history: list[dict]
    open_tickets: list[dict]
    notes: list[str]
    draft: dict | None
    decision: dict
    ticket: dict | None
    message: str


class DecisionError(Exception):
    pass


class Agent:
    def __init__(self, s: Settings, rag, tools: MaintenanceClient | None = None, path: Path | None = None):
        self.s, self.rag, self.tools = s, rag, tools or MaintenanceClient(s)
        path = path or ROOT / "data" / "agent.db"
        path.parent.mkdir(parents=True, exist_ok=True)
        self.saver = SqliteSaver(sqlite3.connect(path, check_same_thread=False))
        g = StateGraph(State)
        for name in ("analyser", "rechercher", "consulter", "preparer", "approuver", "creer"):
            g.add_node(name, getattr(self, name))
        g.add_edge(START, "analyser")
        g.add_conditional_edges("analyser", lambda st: "stop" if st.get("answer") else "suite", {"stop": END, "suite": "rechercher"})
        g.add_conditional_edges("rechercher", lambda st: "oui" if st.get("equipment_id") else "non", {"oui": "consulter", "non": END})
        g.add_conditional_edges("consulter", lambda st: "oui" if st["wants_ticket"] else "non", {"oui": "preparer", "non": END})
        g.add_edge("preparer", "approuver")
        g.add_conditional_edges("approuver", lambda st: "oui" if st["decision"]["approved"] else "non", {"oui": "creer", "non": END})
        g.add_edge("creer", END)
        self.graph = g.compile(checkpointer=self.saver)

    # --- étapes ---
    def analyser(self, st: State) -> State:
        groups, parc = USERS[st["username"]].groups, load_equipment()
        q, eid = st["question"], st.get("equipment_id") or named_equipment(st["question"])
        if eid and (eid not in parc or not parc[eid].visible_to(groups)):
            return {"equipment_id": None, "answer": Answer(status="insufficient_sources", answer="Équipement introuvable ou accès refusé.").model_dump()}
        if not eid and (docs := set(named_documents(q) or named_documents(st.get("photo_text", "")))):
            match = [e.equipment_id for e in parc.values() if e.document_id in docs and e.visible_to(groups)]
            eid = match[0] if len(match) == 1 else None
        asked = bool(TICKET.search(q))
        if asked and not eid:
            mine = ", ".join(e.equipment_id for e in parc.values() if e.visible_to(groups))
            return {"equipment_id": None, "answer": Answer(status="needs_clarification", answer="",
                    clarification_question=f"Pour quel équipement préparer le ticket ? ({mine})").model_dump()}
        return {"equipment_id": eid, "wants_ticket": bool(eid) and (asked or bool(SYMPTOM.search(q))), "notes": []}

    def rechercher(self, st: State) -> State:
        eid = st.get("equipment_id")
        groups = USERS[st["username"]].groups
        ids = [load_equipment()[eid].document_id] if eid else None
        if not ids and (seen := named_documents(st.get("photo_text", ""))) and not named_documents(st["question"]):
            ids = seen  # le filtre de groupes s'applique dans la recherche
        return {"answer": self.rag.ask(st["question"], groups, document_ids=ids).model_dump()}

    def consulter(self, st: State) -> State:
        try:
            get = lambda name: self.tools.call(st["username"], name, equipment_id=st["equipment_id"])["items"]
            return {"history": get("get_equipment_history"), "open_tickets": get("get_open_tickets")}
        except Exception:  # panne du service : la réponse documentaire reste utile
            return {"history": [], "open_tickets": [], "wants_ticket": False,
                    "notes": ["Le service de maintenance ne répond pas : historique et tickets indisponibles."]}

    def preparer(self, st: State) -> State:
        eq, a = load_equipment()[st["equipment_id"]], st["answer"]
        symptom = " ".join(st["question"].split())[:300]
        lines = [f"Signalement de {st['username']} : {symptom}"]
        if a["status"] == "answered" and a["citations"]:
            c = a["citations"][0]
            lines.append(f"Information du manuel : {a['answer'][:500]} (source : {c['titre']}, page {c['page']})")
        if st["history"]:
            lines.append(f"Dernière intervention : {st['history'][0]['date']}, {st['history'][0]['description']}")
        title, description = f"{eq.nom} : {symptom}"[:110], "\n".join(lines)
        notes = [f"{len(st['open_tickets'])} ticket déjà ouvert sur cet équipement : vérifiez qu'il ne s'agit pas du même problème."] if st["open_tickets"] else []
        return {"notes": notes, "draft": {"equipment_id": eq.equipment_id, "title": title, "description": description,
                "digest": content_hash(eq.equipment_id, title, description), "created": time.time()}}

    def approuver(self, st: State) -> State:
        return {"decision": interrupt({"draft": st["draft"]})}  # l'exécution s'arrête ici, état conservé sur disque

    def creer(self, st: State, config) -> State:
        d, thread = st["draft"], config["configurable"]["thread_id"]
        token = approval_token(self.s, st["username"], thread, st["decision"]["digest"])
        try:
            t = self.tools.call(st["username"], "create_ticket", equipment_id=d["equipment_id"], title=d["title"],
                                description=d["description"], approval_token=token)
            return {"ticket": t, "message": f"Ticket n° {t['id']} créé."}
        except ToolRefused:
            return {"message": "Le service de maintenance a refusé la création du ticket."}

    # --- utilisation ---
    def _reply(self, thread: str, st: State) -> AgentReply:
        waiting = bool(self.graph.get_state(self._cfg(thread)).next)
        d = st.get("draft")
        return AgentReply(thread_id=thread, answer=st["answer"], equipment_id=st.get("equipment_id"), history=st.get("history") or [],
                          open_tickets=st.get("open_tickets") or [], notes=st.get("notes") or [], ticket=st.get("ticket"), message=st.get("message", ""),
                          awaiting_approval=waiting, draft=TicketDraft(**{k: d[k] for k in TicketDraft.model_fields}) if d and waiting else None)

    @staticmethod
    def _cfg(thread: str) -> dict:
        return {"configurable": {"thread_id": thread}}

    def ask(self, question: str, username: str, equipment_id: str | None = None, photo_text: str = "") -> AgentReply:
        thread = uuid.uuid4().hex
        self.graph.invoke({"question": question, "username": username, "equipment_id": equipment_id, "photo_text": photo_text}, self._cfg(thread))
        return self._reply(thread, self.graph.get_state(self._cfg(thread)).values)

    def decide(self, thread: str, username: str, approved: bool, digest: str) -> AgentReply:
        snap = self.graph.get_state(self._cfg(thread))
        st = snap.values
        if not st or st.get("username") != username:
            raise DecisionError("Demande introuvable")
        if not snap.next:  # déjà traitée : même réponse, aucun second ticket
            return self._reply(thread, st)
        if approved and digest != st["draft"]["digest"]:
            raise DecisionError("Le contenu approuvé ne correspond pas au brouillon")
        if approved and time.time() - st["draft"]["created"] > self.s.approval_minutes * 60:
            raise DecisionError("Brouillon expiré, refaites la demande")
        self.graph.invoke(Command(resume={"approved": approved, "digest": digest}), self._cfg(thread))
        reply = self._reply(thread, self.graph.get_state(self._cfg(thread)).values)
        reply.message = reply.message or "Ticket annulé, rien n'a été créé."
        return reply
