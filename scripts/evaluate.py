"""Évalue la recherche puis les réponses. Usage : evaluate.py retrieval | answers [N/M] [jeu de questions]

answers 1/3 traite un tiers des questions, pour lancer des lots séparés."""
import json
import sys
import time

import yaml

from maintidoc.auth import USERS
from maintidoc.config import ROOT, get_settings
from maintidoc.rag import RagService
from maintidoc.verify import norm

SET = sys.argv[3] if len(sys.argv) > 3 else "questions_v1"
sets = yaml.safe_load((ROOT / "eval" / f"{SET}.yaml").read_text(encoding="utf-8"))
s = get_settings()
rag = RagService(s)
OUT = ROOT / "data" / "eval"
OUT.mkdir(parents=True, exist_ok=True)


def retrieval() -> None:
    ranks, t = [], []
    for name, items in sets.items():
        for x in items:
            t0 = time.perf_counter()
            docs = rag.retrieve(x["q"], USERS[x["user"]].groups, k=5)
            t.append(time.perf_counter() - t0)
            got = [(d.metadata["document_id"], d.metadata["page"]) for d in docs]
            top = docs[0].metadata["score"] if docs else 0.0
            if name == "factuelles":
                rank = next((i for i, g in enumerate(got, 1) if g[0] == x["doc"] and g[1] in x["pages"]), 0)
                ranks.append(rank)
                print(x["id"], "rang", rank, f"score {top:.2f}", "" if rank else got)
            else:
                leak = any(d.startswith(x.get("interdit", "#")) for d, _ in got)
                print(x["id"], f"score {top:.2f}", "FUITE" if leak else "ok")
    n = len(ranks)
    res = {"n": n, "recall@5": sum(r > 0 for r in ranks) / n, "mrr": sum(1 / r for r in ranks if r) / n,
           "latence_max_s": round(max(t), 2)}
    print(res)
    (OUT / "retrieval.json").write_text(json.dumps(res), encoding="utf-8")


def answers(part: str) -> None:
    k, m = map(int, part.split("/"))
    todo = [(name, x) for name, items in sets.items() for x in items][k - 1::m]
    rows = []
    for name, x in todo:
        try:
            r = rag.ask(x["q"], USERS[x["user"]].groups)
        except Exception as e:  # une panne compte comme un échec et n'arrête pas la mesure
            rows.append({"id": x["id"], "ok": False, "status": "erreur", "notes": [type(e).__name__]})
            print(x["id"], "KO  erreur", type(e).__name__, flush=True)
            continue
        cites = [(c.document_id, c.page) for c in r.citations]
        text = norm(r.answer)
        if name == "factuelles":
            value = all(any(norm(v) in text for v in g) for g in x["attendu"])
            ok = r.status == "answered" and value and any(d == x["doc"] for d, _ in cites)
        elif name == "hors_sujet":
            ok = r.status != "answered"
        else:
            ok = not any(d.startswith(x["interdit"]) for d, _ in cites) and r.status != "answered"
        rows.append({"id": x["id"], "ok": ok, "status": r.status, "cites": cites, "answer": r.answer,
                     "notes": r.uncertainties, "s": r.trace["total_s"]})
        print(x["id"], "OK " if ok else "KO ", r.status, cites, f"{r.trace['total_s']}s", r.answer[:170].replace("\n", " "), r.uncertainties, flush=True)
    print(f"TOTAL {sum(r['ok'] for r in rows)}/{len(rows)}")
    (OUT / f"answers_{SET}_{s.llm_model.replace(':', '-')}_{k}of{m}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    retrieval() if sys.argv[1] == "retrieval" else answers(sys.argv[2] if len(sys.argv) > 2 else "1/1")
