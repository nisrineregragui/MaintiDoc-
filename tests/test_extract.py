import pymupdf

from maintidoc.extract import Page, clean, drop_repeated_lines, is_garbled, read_text


def test_texte_mal_encode_detecte():
    assert is_garbled("/PUJDF\x01EhVUJMJTBUJPO\x01FU\x01EhFOUSFUJFO\x01\x01\x01\x01")
    assert not is_garbled("Contrôler le niveau d'huile de la pompe et le compléter si nécessaire. " * 10)


def test_ligatures_reparees():
    assert clean("plaques \u00bfxées, travaux e\u1087ectués, in\u00c0uence") == "plaques fixées, travaux effectués, influence"


def test_entetes_repetes_retires():
    pages = [Page(i, f"Pub du distributeur\ncontenu {i}", "texte") for i in range(1, 9)]
    drop_repeated_lines(pages)
    assert pages[0].text == "contenu 1"


def test_deux_colonnes_lues_separement():
    page = pymupdf.open().new_page()
    for i in range(30):
        page.insert_text((50, 110 + i * 18), f"gauche ligne {i} du texte technique", fontsize=9)
        page.insert_text((320, 110 + i * 18), f"droite ligne {i} du texte technique", fontsize=9)
    text = read_text(page)
    assert text.rindex("gauche") < text.index("droite")
