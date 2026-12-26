"""Adapte le reranker sur le processeur puis compare trois versions sur des manuels jamais appris.

Usage : train_reranker.py candidats | initial | entrainer [époques] | adapte"""
import csv
import json
import math
import os
import random
import sys
import time

os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
import torch
from sentence_transformers import CrossEncoder

from maintidoc.config import ROOT, get_settings
from maintidoc.rag import RagService

DATA, MODELS = ROOT / "data" / "reranker", ROOT / "data" / "models"
CANDIDATES, MAX_LEN = DATA / "candidats.json", 256


def rows(*lots: str) -> list[dict]:
    """Lignes du lot. La colonne « verifie » (1, 0 ou x) remplace la proposition automatique quand elle est remplie."""
    out = []
    with (DATA / "a_verifier.csv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["lot"] in lots and r["verifie"].lower() != "x":
                out.append({**r, "label": float(r["verifie"] or r["propose"]), "relu": bool(r["verifie"])})
    return out


def text(modele: str, passage: str) -> str:
    return f"{modele}\n{passage}"


def candidates() -> None:
    """20 passages trouvés par la recherche pour chaque question de validation et de test."""
    rag, out = RagService(get_settings()), []
    groups = {"P": ["tech_pompes"], "C": ["tech_compresseurs"]}
    for r in rows("validation", "test"):
        if r["label"] == 1:
            docs = rag.retrieve(r["question"], groups[r["element_id"][0]], k=20, rerank=False)
            out.append({"id": r["id"], "lot": r["lot"], "question": r["question"], "bon": r["element_id"],
                        "passages": [[d.metadata["element_id"], text(d.metadata["modele"], d.page_content)] for d in docs]})
    CANDIDATES.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(len(out), "questions,", sum(any(p[0] == x["bon"] for p in x["passages"]) for x in out), "avec le bon passage dans les 20")


def measure(model: CrossEncoder | None, lot: str) -> dict:
    ndcg = mrr = first = n = 0
    for x in json.loads(CANDIDATES.read_text(encoding="utf-8")):
        if x["lot"] != lot:
            continue
        order = [e for e, _ in x["passages"]]
        if model:
            scores = model.predict([(x["question"], t) for _, t in x["passages"]], batch_size=20, show_progress_bar=False)
            order = [e for _, e in sorted(zip(scores, order), key=lambda p: -p[0])]
        rank = order.index(x["bon"]) + 1 if x["bon"] in order else 0
        ndcg += 1 / math.log2(rank + 1) if 0 < rank <= 5 else 0
        mrr += 1 / rank if 0 < rank <= 10 else 0
        first += rank == 1
        n += 1
    return {"n": n, "nDCG@5": round(ndcg / n, 3), "MRR@10": round(mrr / n, 3), "premier": round(first / n, 3)}


def save(name: str, res: dict) -> None:
    path = ROOT / "data" / "eval" / "reranker.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    path.write_text(json.dumps(old | {name: res}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(name, res, flush=True)


def load(name: str) -> CrossEncoder:
    return CrossEncoder(str(MODELS / name), device="cpu", max_length=MAX_LEN, local_files_only=True)


def train(epochs: int) -> None:
    random.seed(7), torch.manual_seed(7), torch.set_num_threads(max(1, (os.cpu_count() or 4) // 2))
    ce, data, t0 = load("reranker"), rows("entrainement"), time.time()
    net, tok = ce.model, ce.tokenizer
    opt = torch.optim.AdamW(net.parameters(), lr=2e-5, weight_decay=0.01)
    size, steps = 16, epochs * math.ceil(len(data) / 16)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda i: min((i + 1) / (0.1 * steps), max(0.0, (steps - i) / (0.9 * steps))))
    loss_f = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(4.0))
    best = measure(ce, "validation")
    print("validation avant", best, "exemples", len(data), "relus", sum(r["relu"] for r in data), flush=True)
    for ep in range(epochs):
        random.shuffle(data)
        net.train()
        for i in range(0, len(data), size):
            b = data[i:i + size]
            enc = tok([r["question"] for r in b], [text(r["modele"], r["passage"]) for r in b], padding=True, truncation=True, max_length=MAX_LEN, return_tensors="pt")
            loss = loss_f(net(**enc).logits.squeeze(-1), torch.tensor([r["label"] for r in b]))
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step(), sched.step(), opt.zero_grad()
            if i % (size * 10) == 0:
                print(ep + 1, i, round(loss.item(), 3), f"{time.time() - t0:.0f}s", flush=True)
        net.eval()
        val = measure(ce, "validation")
        print("epoque", ep + 1, val, flush=True)
        if val["nDCG@5"] > best["nDCG@5"] or not (MODELS / "reranker-adapte").exists():
            best = max(best, val, key=lambda v: v["nDCG@5"])
            ce.save_pretrained(str(MODELS / "reranker-adapte"))
            (MODELS / "reranker-adapte" / "version.json").write_text(json.dumps({
                "version": "reranker-adapte-v1", "epoque": ep + 1, "validation": val, "exemples": len(data),
                "exemples_relus": sum(r["relu"] for r in data), "graine": 7}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "candidats":
        candidates()
    elif what == "initial":
        save("sans reranker", measure(None, "test"))
        save("reranker initial", measure(load("reranker"), "test"))
    elif what == "entrainer":
        train(int(sys.argv[2]) if len(sys.argv) > 2 else 2)
    else:
        save("reranker adapté", measure(load("reranker-adapte"), "test"))
