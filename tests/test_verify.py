from langchain_core.documents import Document

from maintidoc.schemas import DraftAnswer
from maintidoc.verify import closest_excerpt, quote_supported, tidy, verify

PASSAGE = "Si la température du palier dépasse 90 °C, arrêter la pompe et contrôler le graissage."


def doc(i=1, text=PASSAGE):
    return Document(page_content=text, metadata={
        "document_id": "P99", "titre": "Notice", "fabricant": "Test", "modele": "X", "version": "1",
        "page": 12, "element_id": f"P99_p12_t{i}", "score": 0.7})


def draft(**kw):
    base = {"status": "answered", "answer": "Arrêter la pompe au-delà de 90 °C.",
            "citations": [{"source": "S1", "quote": "température du palier dépasse 90 °C"}],
            "clarification_question": None}
    return DraftAnswer(**(base | kw))


def test_citation_valide_pointe_vers_la_page():
    r = verify(draft(), [doc()])
    assert r.status == "answered" and r.citations[0].page == 12 and not r.uncertainties


def test_source_inventee_remplacee_par_le_vrai_passage():
    r = verify(draft(citations=[{"source": "S7", "quote": "température du palier dépasse 90 °C"}]), [doc()])
    assert r.status == "answered" and r.citations[0].page == 12 and r.citations[0].quote in PASSAGE


def test_reponse_sans_preuve_masquee():
    r = verify(draft(answer="Remplacer le joint toutes les 500 heures.",
                     citations=[{"source": "S1", "quote": "remplacer le joint toutes les 500 heures"}]), [doc()])
    assert r.status == "insufficient_sources" and "500" not in r.answer and not r.citations


def test_citation_exacte_mais_hors_sujet_remplacee():
    table = doc(1, "Dimensions de la bride de refoulement ISO 7005 PN16 40 84 110 150")
    vrai = doc(2, "Les paliers doivent être regraissés après 1000 heures de fonctionnement.")
    r = verify(draft(answer="Regraisser les paliers après 1000 heures de fonctionnement.",
                     citations=[{"source": "S1", "quote": "Dimensions de la bride de refoulement"}]), [table, vrai])
    assert [c.element_id for c in r.citations] == ["P99_p12_t2"]


def test_valeur_sans_preuve_masque_la_reponse():
    r = verify(draft(answer="Arrêter la pompe au-delà de 90 °C, contrôler le graissage après 48 heures."), [doc()])
    assert r.status == "insufficient_sources" and "48" not in r.answer and r.citations


def test_extrait_tolerant_aux_accents_et_coupures():
    assert quote_supported("arreter la pompe et controler le graissage", PASSAGE)
    assert not quote_supported("la pompe", PASSAGE)


def test_clarification_a_toujours_une_question():
    r = verify(draft(status="needs_clarification", citations=[]), [doc()])
    assert r.clarification_question


def test_milliers_avec_ou_sans_espace():
    d = doc(text="Renouveler la graisse après 15 000 heures de service.")
    r = verify(draft(answer="Après 15000 heures.", citations=[{"source": "S1", "quote": "après 15000 heures de service"}]), [d])
    assert r.status == "answered" and not r.uncertainties


def test_tableau_reformule_remplace_par_le_vrai_texte():
    table = "Caractéristiques\nchamp de température MCV(S) -20°C à 120°C [°C]\npression maximum 25 bar"
    assert "-20°C à 120°C" in closest_excerpt("champ de température [°C] 120°C", table)
    assert closest_excerpt("champ de température [°C] 140°C", table) is None
    assert closest_excerpt("vidanger le carter après 120 heures", table) is None


def test_renvois_internes_retires():
    assert tidy("Selon la source S1, vidanger l'huile (S1).") == "Vidanger l'huile."
