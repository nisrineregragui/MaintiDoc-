"""Chaîne RAG LangChain : recherche filtrée, génération structurée, contrôle des citations."""
import time

import yaml
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama

from .config import ROOT, Settings
from .schemas import Answer, DraftAnswer
from .store import AccessRetriever, make_client, make_embeddings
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
        self.embeddings = make_embeddings(s, on_cpu=True)
        cfg = yaml.safe_load((ROOT / "prompts" / "answer_v1.yaml").read_text(encoding="utf-8"))
        self.prompt_version = cfg["version"]
        prompt = ChatPromptTemplate.from_messages([("system", cfg["system"]), ("human", cfg["human"])])
        llm = ChatOllama(model=s.llm_model, base_url=s.ollama_url, temperature=0, num_ctx=s.context_tokens,
                         num_predict=s.answer_tokens, keep_alive="15m", client_kwargs={"timeout": s.llm_timeout_s})
        self.chain = prompt | llm.with_structured_output(DraftAnswer, method="json_schema")

    def retrieve(self, question: str, groups: list[str], document_id: str | None = None) -> list[Document]:
        return AccessRetriever(client=self.client, embeddings=self.embeddings, collection=self.s.collection,
                               groups=groups, document_id=document_id, k=self.s.top_k).invoke(question)

    def ask(self, question: str, groups: list[str], document_id: str | None = None) -> Answer:
        t0 = time.perf_counter()
        docs = self.retrieve(question, groups, document_id)
        t1 = time.perf_counter()
        best = max((d.metadata["score"] for d in docs), default=0.0)
        docs = [d for d in docs if d.metadata["score"] >= self.s.min_score]
        if docs:
            draft = self.chain.invoke({"sources": format_sources(docs), "question": question})
            result = verify(draft, docs)
        else:
            result = Answer(status="insufficient_sources", answer=NO_SOURCE)
        result.trace = {
            "model": self.s.llm_model, "embed_model": self.s.embed_model, "index": self.s.collection,
            "prompt": self.prompt_version, "best_score": round(best, 3),
            "retrieval_s": round(t1 - t0, 2), "total_s": round(time.perf_counter() - t0, 2),
        }
        return result
