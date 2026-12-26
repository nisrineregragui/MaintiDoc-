"""Extrait, découpe et indexe le corpus. Usage : python scripts/ingest.py [--extract-only | --index-only] [--rebuild]"""
import hashlib
import json
import sys
import time
import uuid
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone

from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import models

from maintidoc.catalogue import PDF_DIR, load_catalogue
from maintidoc.config import ROOT, get_settings
from maintidoc.extract import extract_pages
from maintidoc.store import make_client, make_embeddings

CHUNKS = ROOT / "data" / "chunks.jsonl"
STATS = ROOT / "data" / "extraction.json"


def process(doc_id: str, size: int, overlap: int):
    doc = load_catalogue()[doc_id]
    path = PDF_DIR / f"{doc_id}.pdf"
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap)
    pages = extract_pages(path)
    chunks = []
    for p in pages:
        parts = [t for t in splitter.split_text(p.text) if len(t) >= 40]
        for n, text in enumerate(parts, 1):  # un passage ne chevauche jamais deux pages
            chunks.append({
                "document_id": doc_id, "version": doc.version, "page": p.number,
                "element_id": f"{doc_id}_p{p.number}_t{n}", "famille": doc.famille,
                "fabricant": doc.fabricant, "modele": doc.modele, "titre": doc.titre,
                "langue": doc.langue, "groups": doc.groups, "extraction": p.method, "text": text,
            })
    stats = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "pages": len(pages), "passages": len(chunks),
             "ocr": [p.number for p in pages if p.method == "ocr"], "vides": [p.number for p in pages if p.method == "vide"]}
    return doc_id, chunks, stats


def main() -> None:
    s, t0 = get_settings(), time.time()
    if "--index-only" in sys.argv:
        chunks = [json.loads(x) for x in CHUNKS.read_text(encoding="utf-8").splitlines()]
        docs = json.loads(STATS.read_text(encoding="utf-8"))
    else:
        ids = sorted(load_catalogue(), key=lambda i: -(PDF_DIR / f"{i}.pdf").stat().st_size)
        chunks, docs = [], {}
        with ProcessPoolExecutor(4) as ex:
            n = len(ids)
            for doc_id, c, st in ex.map(process, ids, [s.chunk_chars] * n, [s.chunk_overlap] * n):
                chunks += c
                docs[doc_id] = st
        CHUNKS.parent.mkdir(exist_ok=True)
        CHUNKS.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in chunks), encoding="utf-8")
        STATS.write_text(json.dumps(docs, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(chunks)} passages, extraction {time.time() - t0:.0f}s", flush=True)
    if "--extract-only" in sys.argv:
        return

    client, emb = make_client(s), make_embeddings(s)
    dim = len(emb.embed_query("test"))
    if "--rebuild" in sys.argv and client.collection_exists(s.collection):
        client.delete_collection(s.collection)
    if not client.collection_exists(s.collection):
        client.create_collection(s.collection, vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE))
        for field in ("groups", "document_id"):
            client.create_payload_index(s.collection, field, models.PayloadSchemaType.KEYWORD)

    # Reprise : seuls les passages nouveaux ou modifiés sont recalculés, les passages disparus sont retirés.
    old, offset = {}, None
    while True:
        points, offset = client.scroll(s.collection, limit=1000, offset=offset, with_vectors=False)
        old |= {p.id: p.payload for p in points}
        if offset is None:
            break
    by_id = {str(uuid.uuid5(uuid.NAMESPACE_URL, c["element_id"])): c for c in chunks}
    if gone := [i for i in old if i not in by_id]:
        client.delete(s.collection, models.PointIdsList(points=gone))
    todo = [(i, c) for i, c in by_id.items() if old.get(i) != c]
    print(f"a indexer : {len(todo)}/{len(chunks)}", flush=True)
    batch = 32
    for n in range(0, len(todo), batch):
        part = todo[n:n + batch]
        vecs = emb.embed_documents([f"{c['fabricant']} {c['modele']} ({c['famille']})\n{c['text']}" for _, c in part])
        client.upsert(s.collection, [models.PointStruct(id=i, vector=v, payload=c) for (i, c), v in zip(part, vecs)])
        if n // batch % 10 == 0:
            print(f"index {n + len(part)}/{len(todo)} {time.time() - t0:.0f}s", flush=True)
    manifest = {"date": datetime.now(timezone.utc).isoformat(), "collection": s.collection, "embed_model": s.embed_model,
                "dimension": dim, "chunk_chars": s.chunk_chars, "chunk_overlap": s.chunk_overlap,
                "passages": len(chunks), "documents": docs}
    (ROOT / "corpus" / "index_manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    print("termine", client.count(s.collection).count, f"{time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
