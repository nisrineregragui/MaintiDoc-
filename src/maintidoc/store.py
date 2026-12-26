"""Index Qdrant : tout accès passe par un filtre de groupes appliqué avant la recherche."""
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_ollama import OllamaEmbeddings
from qdrant_client import QdrantClient, models

from .config import Settings


def make_client(s: Settings) -> QdrantClient:
    return QdrantClient(url=s.qdrant_url, timeout=60)


def make_embeddings(s: Settings, on_cpu: bool = False) -> OllamaEmbeddings:
    """on_cpu : pour une question isolée, laisse toute la mémoire du GPU au modèle de réponse."""
    return OllamaEmbeddings(model=s.embed_model, base_url=s.ollama_url, num_gpu=0 if on_cpu else None,
                            keep_alive=900)


def access_filter(groups: list[str], document_id: str | None = None) -> models.Filter:
    if not groups:
        raise PermissionError("aucun groupe")
    must = [models.FieldCondition(key="groups", match=models.MatchAny(any=groups))]
    if document_id:
        must.append(models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id)))
    return models.Filter(must=must)


class AccessRetriever(BaseRetriever):
    client: QdrantClient
    embeddings: OllamaEmbeddings
    collection: str
    groups: list[str]
    document_id: str | None = None
    k: int = 5
    model_config = {"arbitrary_types_allowed": True}

    def _get_relevant_documents(self, query: str, *, run_manager=None) -> list[Document]:
        hits = self.client.query_points(
            self.collection,
            query=self.embeddings.embed_query(query),
            query_filter=access_filter(self.groups, self.document_id),
            limit=self.k,
            with_payload=True,
        ).points
        out = []
        for h in hits:
            meta = dict(h.payload)
            out.append(Document(page_content=meta.pop("text"), metadata={**meta, "score": h.score}))
        return out
