"""Extrait les figures du corpus dans data/figures et leur description dans data/figures.jsonl."""
import json
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from maintidoc.catalogue import PDF_DIR, load_catalogue
from maintidoc.config import ROOT
from maintidoc.figures import extract_figures

OUT = ROOT / "data" / "figures"


def process(doc_id: str) -> list[dict]:
    doc = load_catalogue()[doc_id]
    return [{
        "document_id": doc_id, "version": doc.version, "page": f.page, "element_id": f"{doc_id}_p{f.page}_f{f.number}",
        "famille": doc.famille, "fabricant": doc.fabricant, "modele": doc.modele, "titre": doc.titre,
        "langue": doc.langue, "groups": doc.groups, "bbox": f.bbox, "caption": f.caption, "context": f.context, "file": f.path,
    } for f in extract_figures(PDF_DIR / f"{doc_id}.pdf", OUT)]


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    ids = sorted(load_catalogue(), key=lambda i: -(PDF_DIR / f"{i}.pdf").stat().st_size)
    with ProcessPoolExecutor(3) as ex:
        rows = [r for part in ex.map(process, ids) for r in part]
    rows.sort(key=lambda r: (r["document_id"], r["page"], r["element_id"]))
    (ROOT / "data" / "figures.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    print(len(rows), "figures,", sum(bool(r["caption"]) for r in rows), "avec legende,", f"{time.time() - t0:.0f}s")
    print(dict(sorted(Counter(r["document_id"] for r in rows).items())))


if __name__ == "__main__":
    main()
