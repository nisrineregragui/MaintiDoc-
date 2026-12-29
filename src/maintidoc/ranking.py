"""Fusion de plusieurs classements et reclassement par un petit reranker multilingue."""
from functools import lru_cache
from threading import Lock

from langchain_core.documents import Document

from . import vision


def fuse(rankings: list[list[str]], k: int = 60) -> list[str]:
    """Reciprocal Rank Fusion : un élément bien placé dans plusieurs classements passe devant."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking, 1):
            scores[key] = scores.get(key, 0.0) + 1 / (k + rank)
    return sorted(scores, key=lambda key: -scores[key])


@lru_cache
def _model(name: str):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(str(vision.MODELS / name), device="cpu", max_length=256, local_files_only=True)


_loading = Lock()


def load(name: str):
    """Un seul chargement, même si deux demandes arrivent ensemble."""
    with _loading:
        return _model(name)


def rerank(question: str, texts: list[str], name: str = "reranker") -> list[float]:
    return load(name).predict([(question, t) for t in texts], batch_size=16, show_progress_bar=False).tolist() if texts else []


def available(name: str) -> bool:
    return bool(name) and (vision.MODELS / name / "config.json").exists()


def rerank_documents(question: str, docs: list[Document], name: str) -> list[Document]:
    """Fusionne l'ordre de la recherche et celui du reranker (docs/rapport_tests_etape2.md).
    Même présentation des passages qu'à l'entraînement : modèle de l'équipement, puis texte."""
    scores = rerank(question, [f"{d.metadata['modele']}\n{d.page_content}" for d in docs], name)
    order = [str(i) for i in range(len(docs))]
    return [docs[int(i)] for i in fuse([order, sorted(order, key=lambda i: -scores[int(i)])])]
