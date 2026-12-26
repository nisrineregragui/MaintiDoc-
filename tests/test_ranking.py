from langchain_core.documents import Document

from maintidoc import ranking


def test_fusion_garde_les_deux_avis(monkeypatch):
    docs = [Document(page_content=str(i), metadata={"modele": "X"}) for i in range(4)]
    monkeypatch.setattr(ranking, "rerank", lambda q, texts, name: [0.1, 0.9, 0.2, 0.8])
    got = [d.page_content for d in ranking.rerank_documents("q", docs, "m")]
    assert got[0] == "1" and sorted(got) == ["0", "1", "2", "3"]
    assert not ranking.available("") and not ranking.available("inexistant")
