from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

Status = Literal["answered", "needs_clarification", "insufficient_sources"]


class DraftCitation(BaseModel):
    source: str = Field(description="Identifiant de la source, par exemple S1")
    # Limite transmise au modèle sans rejeter la réponse : évite qu'il recopie un tableau entier.
    quote: str = Field(description="Extrait court recopié mot pour mot depuis la source",
                       json_schema_extra={"maxLength": 200})


class DraftAnswer(BaseModel):
    """Sortie demandée au modèle, avant contrôle."""

    citations: list[DraftCitation] = Field(max_length=2)
    answer: str
    status: Status
    clarification_question: str | None


class Citation(BaseModel):
    document_id: str
    titre: str
    fabricant: str
    modele: str
    version: str
    page: int
    element_id: str
    quote: str


class FigureRef(BaseModel):
    document_id: str
    titre: str
    modele: str
    page: int
    element_id: str
    caption: str


class PhotoAnalysis(BaseModel):
    """Ce que la photo a permis d'établir. La ressemblance seule n'identifie jamais un équipement."""

    text: str = ""
    identified_by: Literal["plaque", "question", "choix", "aucun"] = "aucun"
    candidates: list[str] = []


Short = Annotated[str, StringConstraints(max_length=300)]


class VisualDescription(BaseModel):
    """Sortie du modèle de vision. Elle est montrée à l'utilisateur et n'alimente ni l'agent, ni les tickets."""

    objet: Short
    observations: list[Short] = Field(max_length=4)
    anomalies: list[Short] = Field(max_length=4)
    incertitudes: list[Short] = Field(max_length=4)


class PhotoDescription(VisualDescription):
    warning: str = "Description automatique, à vérifier sur place : le modèle peut inventer des détails. Elle n'identifie pas l'équipement et ne remplace pas un diagnostic."
    trace: dict = {}


class Answer(BaseModel):
    """Réponse contrôlée renvoyée à l'utilisateur."""

    status: Status
    answer: str
    citations: list[Citation] = []
    uncertainties: list[str] = []
    clarification_question: str | None = None
    figures: list[FigureRef] = []
    photo: PhotoAnalysis | None = None
    proposed_action: None = None
    trace: dict = {}


class AskRequest(BaseModel):
    question: str = Field(min_length=3)
    document_id: str | None = None


class TicketDraft(BaseModel):
    equipment_id: str
    title: str
    description: str
    digest: str


class AgentReply(BaseModel):
    """Réponse de l'agent : documentation, historique et brouillon éventuel à approuver."""

    thread_id: str
    answer: Answer
    equipment_id: str | None = None
    history: list[dict] = []
    open_tickets: list[dict] = []
    notes: list[str] = []
    awaiting_approval: bool = False
    draft: TicketDraft | None = None
    ticket: dict | None = None
    message: str = ""


class AgentRequest(BaseModel):
    question: str = Field(min_length=3)
    equipment_id: str | None = None


class DecisionRequest(BaseModel):
    approved: bool
    digest: str = ""
