"""Contrôle déterministe des citations produites par le modèle."""
import re
import unicodedata
from difflib import SequenceMatcher

from langchain_core.documents import Document

from .schemas import Answer, Citation, DraftAnswer

NO_SOURCE = "Je n'ai pas trouvé d'information suffisante dans les documents auxquels vous avez accès."


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9%]+", " ", text).strip()


def quote_supported(quote: str, passage: str) -> bool:
    """L'extrait doit se retrouver dans le passage, à de petites différences près."""
    q, p = norm(quote).split(), norm(passage).split()
    if len(q) < 3:
        return False
    if " ".join(q) in " ".join(p):
        return True
    m = SequenceMatcher(None, q, p, autojunk=False)
    longest = m.find_longest_match().size
    kept = sum(b.size for b in m.get_matching_blocks())
    return longest >= max(3, len(q) * 0.4) and kept >= len(q) * 0.85


def numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", text)}


def verify(draft: DraftAnswer, docs: list[Document]) -> Answer:
    by_id = {f"S{i}": d for i, d in enumerate(docs, 1)}
    kept: dict[str, Citation] = {}
    rejected = 0
    for c in draft.citations:
        doc = by_id.get(c.source.strip().strip("[]").upper())
        if doc is None or not quote_supported(c.quote, doc.page_content):
            rejected += 1
            continue
        m = doc.metadata
        kept.setdefault(m["element_id"], Citation(quote=c.quote, **{k: m[k] for k in Citation.model_fields if k != "quote"}))

    notes = []
    if rejected:
        notes.append(f"{rejected} citation(s) non vérifiable(s) ont été retirées.")
    if draft.status == "insufficient_sources":
        return Answer(status="insufficient_sources", answer=NO_SOURCE)
    if draft.status == "needs_clarification":
        question = draft.clarification_question or "Pouvez-vous préciser le modèle de l'équipement ?"
        return Answer(status="needs_clarification", answer=draft.answer, citations=list(kept.values()),
                      uncertainties=notes, clarification_question=question)
    if not kept:
        return Answer(status="insufficient_sources", answer=NO_SOURCE,
                      uncertainties=["La réponse générée ne citait aucun passage vérifiable, elle n'est pas affichée."])

    cited = " ".join(d.page_content + " " + str(d.metadata.get("modele", "")) for d in docs if d.metadata["element_id"] in kept)
    answer_text = re.sub(r"(?m)^\s*\d+[.)]\s", "", draft.answer)  # numéros de liste
    unknown = sorted(numbers(re.sub(r"\[?S\d+\]?", "", answer_text)) - numbers(cited))
    if unknown:
        notes.append("Valeurs absentes des passages cités, à vérifier : " + ", ".join(unknown))
    return Answer(status="answered", answer=draft.answer, citations=list(kept.values()), uncertainties=notes)
