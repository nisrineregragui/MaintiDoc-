from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["answered", "needs_clarification", "insufficient_sources"]


class DraftCitation(BaseModel):
    source: str = Field(description="Identifiant de la source, par exemple S1")
    quote: str = Field(description="Extrait court recopié mot pour mot depuis la source")


class DraftAnswer(BaseModel):
    """Sortie demandée au modèle, avant contrôle."""

    status: Status
    answer: str
    citations: list[DraftCitation] = Field(default_factory=list, max_length=5)
    clarification_question: str | None = None


class Citation(BaseModel):
    document_id: str
    titre: str
    fabricant: str
    modele: str
    version: str
    page: int
    element_id: str
    quote: str


class Answer(BaseModel):
    """Réponse contrôlée renvoyée à l'utilisateur."""

    status: Status
    answer: str
    citations: list[Citation] = []
    uncertainties: list[str] = []
    clarification_question: str | None = None
    proposed_action: None = None
    trace: dict = {}


class AskRequest(BaseModel):
    question: str = Field(min_length=3)
    document_id: str | None = None
