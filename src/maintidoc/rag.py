"""Chaîne RAG LangChain : recherche filtrée, génération structurée, contrôle des citations."""
import time

import yaml
from PIL import Image
from langchain_core.documents import Document
from langchain_core.exceptions import OutputParserException
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama

from . import vision
from .catalogue import load_catalogue, named_documents
from .config import ROOT, Settings
from .ranking import available, fuse, rerank_documents
from .schemas import Answer, DraftAnswer, FigureRef, PhotoAnalysis
from .store import AccessRetriever, make_client, make_embeddings, previous_passage, search_figures
from .verify import NO_SOURCE, verify


def format_sources(docs: list[Document]) -> str:
    parts = []
    for i, d in enumerate(docs, 1):
        m = d.metadata
        text = d.page_content.replace("FIN DES SOURCES", "")
        parts.append(f"[S{i}] {m['fabricant']} {m['modele']}, page {m['page']}\n{text}")
    return "\n\n".join(parts)


class RagService:
    def __init__(self, s: Settings):
        self.s = s
        self.client = make_client(s)
        self.embeddings = make_embeddings(s)
        cfg = yaml.safe_load((ROOT / "prompts" / "answer_v2.yaml").read_text(encoding="utf-8"))
        self.prompt_version = cfg["version"]
        prompt = ChatPromptTemplate.from_messages([("system", cfg["system"]), ("human", cfg["human"])])
        llm = ChatOllama(model=s.llm_model, base_url=s.ollama_url, temperature=0, num_ctx=s.context_tokens,
                         num_predict=s.answer_tokens, num_gpu=s.gpu_layers, keep_alive="15m", client_kwargs={"timeout": s.llm_timeout_s})
        self.chain = prompt | llm.with_structured_output(DraftAnswer, method="json_schema")

    def retrieve(self, question: str, groups: list[str], document_ids: list[str] | None = None,
                 k: int | None = None, rerank: bool = True) -> list[Document]:
        document_ids = document_ids or named_documents(question) or None
        k = k or self.s.top_k
        rerank = rerank and available(self.s.reranker)
        docs = AccessRetriever(client=self.client, embeddings=self.embeddings, collection=self.s.collection, groups=groups,
                               document_ids=document_ids, k=max(k, self.s.rerank_candidates) if rerank else k).invoke(question)
        return rerank_documents(question, docs, self.s.reranker)[:k] if rerank else docs

    def ask(self, question: str, groups: list[str], document_id: str | None = None,
            document_ids: list[str] | None = None) -> Answer:
        t0 = time.perf_counter()
        document_ids = [document_id] if document_id else document_ids
        docs = self.retrieve(question, groups, document_ids)
        t1 = time.perf_counter()
        best = max((d.metadata["score"] for d in docs), default=0.0)
        docs = [d for d in docs if d.metadata["score"] >= self.s.min_score]
        if docs:
            before = previous_passage(self.client, self.s.collection, groups, docs[0])
            if before and before.metadata["element_id"] not in {d.metadata["element_id"] for d in docs}:
                docs = [before, *docs[:self.s.top_k - 1]]  # le modèle lit les deux pages dans l'ordre
            try:
                draft = self.chain.invoke({"sources": format_sources(docs), "question": question})
                result = verify(draft, docs, question)
            except OutputParserException:
                result = Answer(status="insufficient_sources", answer=NO_SOURCE,
                                uncertainties=["Le modèle a produit une réponse mal formée, elle n'est pas affichée."])
        else:
            result = Answer(status="insufficient_sources", answer=NO_SOURCE)
        result.figures = self.related_figures(question, groups, result)
        result.trace = {
            "model": self.s.llm_model, "embed_model": self.s.embed_model, "index": self.s.collection,
            "prompt": self.prompt_version, "best_score": round(best, 3),
            "figures": self.s.figures_collection, "reranker": self.s.reranker if available(self.s.reranker) else "", "retrieval_s": round(t1 - t0, 2), "total_s": round(time.perf_counter() - t0, 2),
        }
        return result

    def related_figures(self, question: str, groups: list[str], result: Answer, k: int = 2) -> list[FigureRef]:
        """Figures à montrer sous une réponse : seulement dans les documents effectivement cités."""
        if not (ids := sorted({c.document_id for c in result.citations})):
            return []
        return [FigureRef(**f) for f in self.find_figures(question, groups, ids, k)]

    def find_figures(self, question: str, groups: list[str], document_ids: list[str] | None = None, k: int = 5,
                     visual: bool = False) -> list[dict]:
        """Figures liées à une question, par légende. visual=True ajoute le classement CLIP : mesuré moins bon
        en première position (docs/rapport_tests_etape2.md), il reste disponible pour comparaison."""
        ids = document_ids or named_documents(question) or None
        name = self.s.figures_collection
        by_text = search_figures(self.client, name, self.embeddings.embed_query(question), groups, ids, 20 if visual else k)
        if not visual:
            return by_text
        by_image = search_figures(self.client, name, vision.embed_query(question), groups, ids, 20, using="image")
        found = {f["element_id"]: f for f in [*by_image, *by_text]}
        # La légende décrit mieux un schéma technique que CLIP : elle compte double.
        order = fuse([[f["element_id"] for f in r] for r in (by_text, by_text, by_image)])
        return [found[e] for e in order[:k]]

    def similar_figures(self, photo: Image.Image, groups: list[str], k: int = 5) -> list[dict]:
        return search_figures(self.client, self.s.figures_collection, vision.embed_images([photo])[0], groups, None, k, using="image")

    def ask_photo(self, question: str, photo: Image.Image, groups: list[str], document_id: str | None = None) -> Answer:
        """Répond à partir des manuels si l'équipement est établi, sinon demande une précision."""
        t0 = time.perf_counter()
        text = vision.read_text(photo)
        catalogue = load_catalogue()
        visible = lambda ids: [i for i in ids if catalogue[i].visible_to(groups)]
        if document_id:
            ids, how = [document_id], "choix"
        elif named_documents(question):
            ids, how = visible(named_documents(question)), "question"
        else:
            ids, how = visible(named_documents(text)), "plaque"
        similar = self.similar_figures(photo, groups)
        if ids:
            result = self.ask(question, groups, document_ids=ids)
            result.photo = PhotoAnalysis(text=text, identified_by=how, candidates=[catalogue[i].modele for i in ids])
            if how != "plaque":
                result.uncertainties.append("La photo n'a pas permis de confirmer elle-même le modèle de l'équipement.")
        else:
            names = list(dict.fromkeys(f"{f['fabricant']} {f['modele']}" for f in similar if "(general)" not in f["modele"]))[:3]
            result = Answer(status="needs_clarification", answer="", figures=[FigureRef(**f) for f in similar[:3]],
                            clarification_question="Je ne peux pas identifier cet équipement avec certitude. Quel est son modèle "
                                                   "exact, ou pouvez-vous photographier sa plaque signalétique ?",
                            photo=PhotoAnalysis(text=text, candidates=names),
                            trace={"model": self.s.llm_model, "embed_model": self.s.embed_model, "index": self.s.figures_collection})
        result.trace["total_s"] = round(time.perf_counter() - t0, 2)
        return result
