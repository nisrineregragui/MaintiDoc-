"""Catalogue des documents et droits d'accès par groupe."""
import csv
from functools import lru_cache

from pydantic import BaseModel

from .config import ROOT

PDF_DIR = ROOT / "corpus" / "pdf"
FAMILY_GROUPS = {
    "pompe": ["tech_pompes", "responsables"],
    "compresseur": ["tech_compresseurs", "responsables"],
}


class Doc(BaseModel):
    document_id: str
    famille: str
    fabricant: str
    modele: str
    titre: str
    version: str
    langue: str

    @property
    def groups(self) -> list[str]:
        return FAMILY_GROUPS[self.famille]

    def visible_to(self, groups: list[str]) -> bool:
        return bool(set(groups) & set(self.groups))


@lru_cache
def load_catalogue() -> dict[str, Doc]:
    with (ROOT / "corpus" / "catalogue.csv").open(encoding="utf-8") as f:
        docs = [Doc(**row) for row in csv.DictReader(f, delimiter=";")]
    return {d.document_id: d for d in docs}
