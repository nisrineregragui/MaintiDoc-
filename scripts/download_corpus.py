"""Télécharge les PDF de corpus/liste_documents.csv dans corpus/pdf.

Usage : python scripts/download_corpus.py [chemin_du_csv]
Les PDF restent en local (exclus de Git). Seules les URL de la liste sont contactées.
"""
import csv
import hashlib
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "corpus" / "pdf"
MAX_BYTES = 40_000_000


def fetch(row: dict) -> tuple[str, str]:
    dest = OUT / f"{row['id']}.pdf"
    if dest.exists():
        return row["id"], "deja present"
    try:
        req = urllib.request.Request(row["url"], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read(MAX_BYTES + 1)
    except Exception as e:  # le rapport liste chaque échec
        return row["id"], f"ECHEC {e}"
    if len(data) > MAX_BYTES:
        return row["id"], "ECHEC trop volumineux"
    if not data.startswith(b"%PDF"):
        return row["id"], "ECHEC pas un PDF"
    dest.write_bytes(data)
    return row["id"], f"ok {len(data) / 1e6:.1f} Mo sha256={hashlib.sha256(data).hexdigest()[:12]}"


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "corpus" / "liste_documents.csv"
    OUT.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(src.open(encoding="utf-8-sig"), delimiter=";"))
    with ThreadPoolExecutor(4) as ex:
        for i, status in ex.map(fetch, rows):
            print(i, status)
