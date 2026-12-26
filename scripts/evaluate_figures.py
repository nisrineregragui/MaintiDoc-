"""Mesure la recherche de figures. Usage : evaluate_figures.py texte | image | fusion | reclasse [...]"""
import json
import sys
import time

import yaml

from maintidoc import vision
from maintidoc.auth import USERS
from maintidoc.catalogue import named_documents
from maintidoc.config import ROOT, get_settings
from maintidoc.rag import RagService
from maintidoc.ranking import rerank
from maintidoc.store import search_figures

rag = RagService(get_settings())
items = yaml.safe_load((ROOT / "eval" / "figures_v1.yaml").read_text(encoding="utf-8"))["figures"]


def search(mode: str, q: str, groups: list[str]) -> list[dict]:
    if mode == "fusion":
        return rag.find_figures(q, groups, k=10, visual=True)
    if mode == "reclasse":
        found = rag.find_figures(q, groups, k=20, visual=True)
        scores = rerank(q, [f"{f['modele']}. {f['caption']} {f['context']}"[:600] for f in found])
        return [f for _, f in sorted(zip(scores, found), key=lambda p: -p[0])][:10]
    vec = rag.embeddings.embed_query(q) if mode == "texte" else vision.embed_query(q)
    return search_figures(rag.client, rag.s.figures_collection, vec, groups, named_documents(q) or None, 10, using=mode)


out = {}
for mode in sys.argv[1:] or ["texte", "image", "fusion"]:
    ranks, t0 = {}, time.perf_counter()
    for x in items:
        got = search(mode, x["q"], USERS[x["user"]].groups)
        ranks[x["id"]] = next((i for i, f in enumerate(got, 1) if f["document_id"] == x["doc"] and f["page"] in x["pages"]), 0)
    r, n = list(ranks.values()), len(ranks)
    out[mode] = {"recall@1": sum(v == 1 for v in r) / n, "recall@5": sum(0 < v <= 5 for v in r) / n,
                 "mrr@10": sum(1 / v for v in r if v) / n, "s": round((time.perf_counter() - t0) / n, 2)}
    print(mode, {k: round(v, 3) for k, v in out[mode].items()}, ranks, flush=True)
(ROOT / "data" / "eval" / "figures.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
