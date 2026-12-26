"""Ajoute aux figures déjà indexées leur vecteur image (CLIP), sur le processeur."""
import json
import time
import uuid

from PIL import Image
from qdrant_client import models

from maintidoc.config import ROOT, get_settings
from maintidoc.store import make_client
from maintidoc.vision import embed_images


def main() -> None:
    s, t0 = get_settings(), time.time()
    client = make_client(s)
    figures = [json.loads(x) for x in (ROOT / "data" / "figures.jsonl").read_text(encoding="utf-8").splitlines()]
    known = {p.id for p in client.scroll(s.figures_collection, limit=10000)[0] }
    ids = [(str(uuid.uuid5(uuid.NAMESPACE_URL, f["element_id"])), f) for f in figures]
    if missing := [f["element_id"] for i, f in ids if i not in known]:
        raise SystemExit(f"{len(missing)} figures absentes de l'index : lancer d'abord index_figures.py")
    for n in range(0, len(ids), 32):
        part = ids[n:n + 32]
        vecs = embed_images([Image.open(ROOT / "data" / "figures" / f["file"]).convert("RGB") for _, f in part])
        client.update_vectors(s.figures_collection, [models.PointVectors(id=i, vector={"image": v}) for (i, _), v in zip(part, vecs)])
    print("termine", len(ids), f"{time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
