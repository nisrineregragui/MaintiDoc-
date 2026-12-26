"""Résumé de chaque PDF : pages, texte, pages sans texte, langue, titre probable."""
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pymupdf

PDF = Path(__file__).resolve().parents[1] / "corpus" / "pdf"
FR = re.compile(r"\b(le|la|les|des|une|est|pour|avec|dans|sur)\b", re.I)
EN = re.compile(r"\b(the|and|of|is|for|with|to|in|on)\b", re.I)


def audit(p: Path) -> str:
    with pymupdf.open(p) as d:
        t = [pg.get_text() for pg in d]
        title = (d.metadata or {}).get("title") or ""
    fr = sum(len(FR.findall(x)) > len(EN.findall(x)) and len(x) > 200 for x in t)
    en = sum(len(EN.findall(x)) > len(FR.findall(x)) and len(x) > 200 for x in t)
    empty = sum(len(x.strip()) < 50 for x in t)
    head = re.sub(r"\s+", " ", " ".join(t[:2]))[:230]
    return f"{p.stem} p={len(t)} car={sum(map(len, t))} vides={empty} fr={fr} en={en} | {title[:50]} | {head}"


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex:
        print("\n".join(ex.map(audit, sorted(PDF.glob("*.pdf")))))
