"""Index Qdrant : tout accès passe par un filtre de groupes appliqué avant la recherche."""
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_ollama import OllamaEmbeddings
from qdrant_client import QdrantClient, models

from .config import Settings


def make_client(s: Settings) -> QdrantClient:
    return QdrantClient(url=s.qdrant_url, timeout=60)


def make_embeddings(s: Settings) -> OllamaEmbeddings:
    return OllamaEmbeddings(model=s.embed_model, base_url=s.ollama_url, num_gpu=s.gpu_layers,
                            keep_alive=900)


def access_filter(groups: list[str], document_ids: list[str] | None = None) -> models.Filter:
    if not groups:
        raise PermissionError("aucun groupe")
    must = [models.FieldCondition(key="groups", match=models.MatchAny(any=groups))]
    if document_ids:
        must.append(models.FieldCondition(key="document_id", match=models.MatchAny(any=document_ids)))
    return models.Filter(must=must)


def previous_passage(client: QdrantClient, collection: str, groups: list[str], doc: Document) -> Document | None:
    """Fin de la page précédente quand le passage ouvre une page : une phrase ou une liste peut y commencer."""
    m = doc.metadata
    if not m["element_id"].endswith("_t1") or m["page"] < 2:
        return None
    flt = access_filter(groups, [m["document_id"]])
    flt.must.append(models.FieldCondition(key="page", match=models.MatchValue(value=m["page"] - 1)))
    points, _ = client.scroll(collection, scroll_filter=flt, limit=50, with_payload=True)
    if not points:
        return None
    meta = dict(max(points, key=lambda p: int(p.payload["element_id"].rsplit("_t", 1)[1])).payload)
    return Document(page_content=meta.pop("text"), metadata={**meta, "score": m["score"]})


class AccessRetriever(BaseRetriever):
    client: QdrantClient
    embeddings: OllamaEmbeddings
    collection: str
    groups: list[str]
    document_ids: list[str] | None = None
    k: int = 5
    model_config = {"arbitrary_types_allowed": True}

    def _get_relevant_documents(self, query: str, *, run_manager=None) -> list[Document]:
        hits = self.client.query_points(
            self.collection,
            query=self.embeddings.embed_query(query),
            query_filter=access_filter(self.groups, self.document_ids),
            limit=self.k,
            with_payload=True,
        ).points
        out = []
        for h in hits:
            meta = dict(h.payload)
            out.append(Document(page_content=meta.pop("text"), metadata={**meta, "score": h.score}))
        return out


def search_figures(client: QdrantClient, collection: str, vector: list[float], groups: list[str],
                   document_ids: list[str] | None = None, k: int = 5, using: str = "texte") -> list[dict]:
    """Figures les plus proches, avec le même filtre d'accès que le texte. using : « texte » (légende) ou « image »."""
    hits = client.query_points(collection, query=vector, using=using, query_filter=access_filter(groups, document_ids),
                               limit=k, with_payload=True).points
    return [{**h.payload, "score": h.score} for h in hits]
