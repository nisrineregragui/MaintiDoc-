"""Prépare les exemples du reranker : questions générées depuis les passages, puis négatifs difficiles.

Usage : make_pairs.py questions [N]   (N questions en tout, reprise possible)
        make_pairs.py pairs           (crée data/reranker/a_verifier.csv)
Rien n'est « vérifié » ici : chaque ligne doit être validée par une personne avant l'entraînement."""
import csv
import json
import random
import re
import sys
import time

import yaml
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

from maintidoc.catalogue import named_documents
from maintidoc.config import ROOT, get_settings
from maintidoc.rag import RagService
from maintidoc.verify import norm

OUT = ROOT / "data" / "reranker"
QUESTIONS, PAIRS = OUT / "questions.jsonl", OUT / "a_verifier.csv"
# Séparation par document : aucun manuel n'est à la fois appris et évalué.
TEST_DOCS = {"P06", "P13", "P17", "P23", "C04", "C21", "C24"}
VALID_DOCS = {"P05", "P19", "C01", "C22"}
NEGATIVES = 4
PROMPT = """Voici un extrait du manuel de l'équipement « {equipement} ».

{texte}

Écris UNE question courte, en français, qu'un technicien poserait et dont la réponse se trouve dans cet extrait.
La question doit nommer l'équipement et porter sur un point précis (valeur, intervalle, cause, consigne ou étape).
Ne donne pas la réponse et ne parle pas de « l'extrait »."""


class Question(BaseModel):
    question: str = Field(json_schema_extra={"maxLength": 180})


def split(doc_id: str) -> str:
    return "test" if doc_id in TEST_DOCS else "validation" if doc_id in VALID_DOCS else "entrainement"


def read(path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def candidates() -> list[dict]:
    """Passages riches en consignes, tirés à parts égales entre les documents, hors pages des jeux d'évaluation."""
    used = set()
    for name in ("questions_v1", "questions_controle_v1"):
        for x in yaml.safe_load((ROOT / "eval" / f"{name}.yaml").read_text(encoding="utf-8"))["factuelles"]:
            used |= {(x["doc"], p) for p in x["pages"]}
    by_doc: dict[str, list[dict]] = {}
    for c in read(ROOT / "data" / "chunks.jsonl"):
        t = c["text"]
        words = re.findall(r"[A-Za-zÀ-ÿ]{3,}", t)
        useful = len(t) > 350 and len(words) > 50 and sum(ch.isdigit() for ch in t) < 0.12 * len(t) and t.count("....") == 0
        if useful and (c["document_id"], c["page"]) not in used and "(general)" not in c["modele"]:
            by_doc.setdefault(c["document_id"], []).append(c)
    rng = random.Random(7)
    for v in by_doc.values():
        rng.shuffle(v)
    order = []
    for rank in range(max(map(len, by_doc.values()))):
        order += [v[rank] for _, v in sorted(by_doc.items()) if rank < len(v)]
    return order


def questions(total: int) -> None:
    s = get_settings()
    llm = ChatOllama(model=s.llm_model, base_url=s.ollama_url, temperature=0.4, seed=7, num_ctx=2048, num_predict=90,
                     num_gpu=s.gpu_layers, client_kwargs={"timeout": 90}).with_structured_output(Question, method="json_schema")
    done = read(QUESTIONS)
    seen, texts, t0 = {d["element_id"] for d in done}, {norm(d["question"]) for d in done if d["question"]}, time.time()
    kept = len(texts)
    with QUESTIONS.open("a", encoding="utf-8") as f:
        for c in candidates():
            if kept >= total:
                break
            if c["element_id"] in seen:
                continue
            try:
                q = llm.invoke(PROMPT.format(equipement=f"{c['fabricant']} {c['modele']}", texte=c["text"])).question.strip()
            except Exception:  # sortie incomplète : passage ignoré
                q = ""
            if not q.endswith("?") or not 25 <= len(q) <= 200 or norm(q) in texts or "extrait" in q.lower():
                q = ""
            if q and c["document_id"] not in named_documents(q):  # question ambiguë : on nomme l'équipement
                q = f"{q[:-1].strip()} ({c['fabricant']} {c['modele'].split(' / ')[0]}) ?"
            f.write(json.dumps({"element_id": c["element_id"], "document_id": c["document_id"], "question": q}, ensure_ascii=False) + "\n")
            f.flush()
            if q:
                texts.add(norm(q))
                kept += 1
                if kept % 10 == 0:
                    print(kept, f"{time.time() - t0:.0f}s", flush=True)
    print("questions", kept)


def pairs() -> None:
    chunks = {c["element_id"]: c for c in read(ROOT / "data" / "chunks.jsonl")}
    rag, rows = RagService(get_settings()), []
    for n, q in enumerate((x for x in read(QUESTIONS) if x["question"]), 1):
        pos = chunks[q["element_id"]]
        # Négatifs difficiles : passages proches selon la recherche, hors page d'origine et pages voisines.
        near = rag.retrieve(q["question"], pos["groups"], k=20, rerank=False)
        neg = [d.metadata["element_id"] for d in near
               if not (d.metadata["document_id"] == pos["document_id"] and abs(d.metadata["page"] - pos["page"]) <= 1)][:NEGATIVES]
        for eid, label in [(q["element_id"], 1)] + [(e, 0) for e in neg]:
            c = chunks[eid]
            rows.append({"id": f"Q{n:03d}", "lot": split(pos["document_id"]), "question": q["question"], "element_id": eid,
                         "modele": c["modele"], "page": c["page"], "passage": c["text"], "propose": label, "verifie": "", "relecteur": ""})
    with PAIRS.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys(), delimiter=";")
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "exemples a verifier")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    pairs() if sys.argv[1] == "pairs" else questions(int(sys.argv[2]) if len(sys.argv) > 2 else 250)
