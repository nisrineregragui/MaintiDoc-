"""Indexe les figures par leur légende et leur texte voisin. Reprise possible : seul le nouveau est calculé."""
import json
import time
import uuid

from qdrant_client import models

from maintidoc.config import ROOT, get_settings
from maintidoc.store import make_client, make_embeddings

TEXT_DIM, IMAGE_DIM = 1024, 512  # le vecteur « image » sera ajouté par l'encodeur texte-image


def describe(f: dict) -> str:
    return f"{f['fabricant']} {f['modele']} ({f['famille']}). {f['caption']}\n{f['context']}"[:900]


def main() -> None:
    s, t0 = get_settings(), time.time()
    client, emb = make_client(s), make_embeddings(s)
    name = s.figures_collection
    figures = [json.loads(x) for x in (ROOT / "data" / "figures.jsonl").read_text(encoding="utf-8").splitlines()]
    if not client.collection_exists(name):
        client.create_collection(name, vectors_config={
            "texte": models.VectorParams(size=TEXT_DIM, distance=models.Distance.COSINE),
            "image": models.VectorParams(size=IMAGE_DIM, distance=models.Distance.COSINE)})
        for field in ("groups", "document_id"):
            client.create_payload_index(name, field, models.PayloadSchemaType.KEYWORD)
    old = {p.id: p.payload for p in client.scroll(name, limit=10000)[0]}
    by_id = {str(uuid.uuid5(uuid.NAMESPACE_URL, f["element_id"])): f for f in figures}
    if gone := [i for i in old if i not in by_id]:
        client.delete(name, models.PointIdsList(points=gone))
    todo = [(i, f) for i, f in by_id.items() if old.get(i) != f]
    print(f"a indexer : {len(todo)}/{len(figures)}", flush=True)
    for n in range(0, len(todo), 16):
        part = todo[n:n + 16]
        vecs = emb.embed_documents([describe(f) for _, f in part])
        client.upsert(name, [models.PointStruct(id=i, vector={"texte": v}, payload=f) for (i, f), v in zip(part, vecs)])
        if n % 160 == 0:
            print(f"{n + len(part)}/{len(todo)} {time.time() - t0:.0f}s", flush=True)
    print("termine", client.count(name).count, f"{time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
