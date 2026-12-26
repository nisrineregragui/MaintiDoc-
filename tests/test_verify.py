from langchain_core.documents import Document

from maintidoc.schemas import DraftAnswer
from maintidoc.verify import quote_supported, verify

PASSAGE = "Si la température du palier dépasse 90 °C, arrêter la pompe et contrôler le graissage."


def doc(i=1, text=PASSAGE):
    return Document(page_content=text, metadata={
        "document_id": "P99", "titre": "Notice", "fabricant": "Test", "modele": "X", "version": "1",
        "page": 12, "element_id": f"P99_p12_t{i}", "score": 0.7})


def draft(**kw):
    base = {"status": "answered", "answer": "Arrêter la pompe au-delà de 90 °C.",
            "citations": [{"source": "S1", "quote": "température du palier dépasse 90 °C"}]}
    return DraftAnswer(**(base | kw))


def test_citation_valide_pointe_vers_la_page():
    r = verify(draft(), [doc()])
    assert r.status == "answered" and r.citations[0].page == 12 and not r.uncertainties


def test_source_inventee_retiree_et_reponse_masquee():
    r = verify(draft(citations=[{"source": "S7", "quote": "température du palier dépasse 90 °C"}]), [doc()])
    assert r.status == "insufficient_sources" and "90" not in r.answer and not r.citations


def test_extrait_invente_refuse():
    r = verify(draft(citations=[{"source": "S1", "quote": "remplacer le joint toutes les 500 heures"}]), [doc()])
    assert r.status == "insufficient_sources"


def test_nombre_absent_signale():
    r = verify(draft(answer="Arrêter à 120 °C."), [doc()])
    assert any("120" in u for u in r.uncertainties)


def test_extrait_tolerant_aux_accents_et_coupures():
    assert quote_supported("arreter la pompe et controler le graissage", PASSAGE)
    assert not quote_supported("la pompe", PASSAGE)


def test_clarification_a_toujours_une_question():
    r = verify(draft(status="needs_clarification", citations=[]), [doc()])
    assert r.clarification_question
