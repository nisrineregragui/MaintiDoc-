"""Contrôle déterministe des citations produites par le modèle."""
import re
import unicodedata
from difflib import SequenceMatcher

from langchain_core.documents import Document

from .schemas import Answer, Citation, DraftAnswer

NO_SOURCE = "Je n'ai pas trouvé d'information suffisante dans les documents auxquels vous avez accès."


def join_thousands(text: str) -> str:
    """« 15 000 » et « 15000 » désignent la même valeur."""
    return re.sub(r"(?<![\d.,])(\d{1,3})[ \u00a0\u202f](?=000(?!\d))", r"\1", text)


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = join_thousands(text)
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


def closest_excerpt(quote: str, passage: str) -> str | None:
    """Citation reformulée (souvent un tableau) : renvoie le vrai texte du passage s'il contient
    tous ses nombres et presque tous ses mots, sinon None."""
    wanted, values = set(norm(quote).split()), numbers(quote)
    if not values or not values <= numbers(passage):
        return None
    if len(wanted & set(norm(passage).split())) < max(3, len(wanted) * 0.8):
        return None
    lines = [x.strip() for x in passage.splitlines() if x.strip()]
    windows = ["\n".join(lines[i:i + 3]) for i in range(max(1, len(lines) - 2))]
    best = max(windows, key=lambda w: (len(values & numbers(w)), len(wanted & set(norm(w).split()))))
    return best if values <= numbers(best) else None


def tidy(answer: str) -> str:
    """Retire les renvois internes du type « Selon la source S1, », illisibles pour l'utilisateur."""
    answer = re.sub(r"(?i)\b(?:selon|d'après) (?:la |les )?(?:sources? )?S\d+(?:(?:,| et) S\d+)*\s*,?\s*", "", answer)
    answer = re.sub(r"\s*[\[(](?:source )?S\d+(?:[, ]+S\d+)*[\])]", "", answer).strip()
    return answer[:1].upper() + answer[1:]


def numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", join_thousands(text))}


STOP = set("le la les de des du d l un une et ou a au aux en dans sur pour par avec est sont doit doivent etre il elle "
           "que qui ne pas se si ce cette son sa ses plus the of and to in is for".split())


def content_words(text: str) -> set[str]:
    return {w for w in norm(text).split() if w not in STOP and not w.isdigit() and len(w) > 2}


def support(answer: str, values: set[str], passage: str) -> float:
    """0 si le passage ne contient aucune valeur de la réponse, sinon proportion de valeurs et de mots retrouvés."""
    words = content_words(answer)
    overlap = len(words & content_words(passage)) / max(1, len(words))
    if not values:
        return overlap if overlap >= 0.3 else 0.0
    found = len(values & numbers(passage)) / len(values)
    return found + overlap if found and overlap >= 0.15 else 0.0


def excerpt_for(answer: str, values: set[str], passage: str) -> str:
    lines = [x.strip() for x in passage.splitlines() if x.strip()]
    windows = ["\n".join(lines[i:i + 3]) for i in range(max(1, len(lines) - 2))]
    words = content_words(answer)
    return max(windows, key=lambda w: 3 * len(values & numbers(w)) + len(words & content_words(w)))


def verify(draft: DraftAnswer, docs: list[Document], question: str = "") -> Answer:
    if draft.status == "insufficient_sources":
        return Answer(status="insufficient_sources", answer=NO_SOURCE)

    answer = tidy(draft.answer)
    models = " ".join(str(d.metadata.get("modele", "")) for d in docs)
    # Valeurs avancées par la réponse, hors numéros de liste et références de modèles.
    values = numbers(re.sub(r"(?m)^\s*\d+[.)]\s", "", answer)) - numbers(question) - numbers(models)

    by_id = {f"S{i}": d for i, d in enumerate(docs, 1)}
    kept: dict[str, Citation] = {}

    def keep(doc: Document, quote: str) -> None:
        m = doc.metadata
        kept.setdefault(m["element_id"], Citation(quote=quote, **{k: m[k] for k in Citation.model_fields if k != "quote"}))

    # 1. Citations du modèle : extrait réellement présent ET passage qui soutient la réponse.
    for c in draft.citations:
        doc = by_id.get(c.source.strip().strip("[]").upper())
        if doc is None or not support(answer, values, doc.page_content):
            continue
        quote = c.quote.strip()
        if not quote_supported(quote, doc.page_content):
            quote = closest_excerpt(quote, doc.page_content) or excerpt_for(answer, values, doc.page_content)
        keep(doc, quote)

    # 2. Si des valeurs restent sans preuve, chercher le passage récupéré qui les contient vraiment.
    def missing() -> set[str]:
        return values - numbers(" ".join(d.page_content for d in docs if d.metadata["element_id"] in kept))

    if not kept or missing():
        target = missing() if kept else values
        ranked = sorted(docs, key=lambda d: support(answer, target, d.page_content), reverse=True)
        if ranked and support(answer, target, ranked[0].page_content):
            keep(ranked[0], excerpt_for(answer, target, ranked[0].page_content))

    citations = list(kept.values())
    if draft.status == "needs_clarification":
        return Answer(status="needs_clarification", answer=answer if kept else "", citations=citations,
                      clarification_question=draft.clarification_question or "Pouvez-vous préciser le modèle de l'équipement ?")
    if not kept:
        return Answer(status="insufficient_sources", answer=NO_SOURCE,
                      uncertainties=["Aucun passage ne soutenait la réponse générée, elle n'est pas affichée."])
    if missing():  # une valeur sans preuve peut être dangereuse : on montre les passages, pas la réponse
        return Answer(status="insufficient_sources", answer=NO_SOURCE, citations=citations,
                      uncertainties=["La réponse générée contenait des valeurs absentes des passages cités, elle n'est pas affichée."])
    return Answer(status="answered", answer=answer, citations=citations)
