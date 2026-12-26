"""Compare vecteur, reranker et fusion des deux (questions générées et questions écrites à la main)."""
import json
import time

import yaml

from maintidoc.auth import USERS
from maintidoc.config import ROOT, get_settings
from maintidoc.rag import RagService
from maintidoc.ranking import fuse, rerank

s = get_settings()
rag = RagService(s)
cases = {"validation": [], "test": [], "manuelles": []}  # (question, textes, positions acceptées)
for x in json.loads((ROOT / "data" / "reranker" / "candidats.json").read_text(encoding="utf-8")):
    cases[x["lot"]].append((x["question"], [t for _, t in x["passages"]], [i for i, p in enumerate(x["passages"]) if p[0] == x["bon"]]))
for name in ("questions_v1", "questions_controle_v1"):
    for x in yaml.safe_load((ROOT / "eval" / f"{name}.yaml").read_text(encoding="utf-8"))["factuelles"]:
        docs = rag.retrieve(x["q"], USERS[x["user"]].groups, k=20, rerank=False)
        ok = [i for i, d in enumerate(docs) if d.metadata["document_id"] == x["doc"] and d.metadata["page"] in x["pages"]]
        cases["manuelles"].append((x["q"], [f"{d.metadata['modele']}\n{d.page_content}" for d in docs], ok))
rerank("chauffe", ["chauffe"], s.reranker)
out, times = {}, []
for lot, items in cases.items():
    ranks = {"vecteur": [], "reranker": [], "fusion": []}
    for q, texts, ok in items:
        t = time.perf_counter()
        sc = rerank(q, texts, s.reranker)
        times.append(time.perf_counter() - t)
        vec = [str(i) for i in range(len(texts))]
        rr = sorted(vec, key=lambda i: -sc[int(i)])
        for name, order in {"vecteur": vec, "reranker": rr, "fusion": fuse([vec, rr])}.items():
            ranks[name].append(next((n for n, i in enumerate(order, 1) if int(i) in ok), 0))
    out[lot] = {k: {"n": len(r), "premier": round(sum(x == 1 for x in r) / len(r), 3), "rappel@4": round(sum(0 < x <= 4 for x in r) / len(r), 3),
                    "mrr@10": round(sum(1 / x for x in r if 0 < x <= 10) / len(r), 3)} for k, r in ranks.items()}
    for k, v in out[lot].items():
        print(lot, k, v, flush=True)
print("temps du reranker : mediane", round(sorted(times)[len(times) // 2], 2), "s, max", round(max(times), 2), "s")
(ROOT / "data" / "eval" / "fusion.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
