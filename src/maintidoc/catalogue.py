"""Catalogue des documents et droits d'accès par groupe."""
import csv
import re
import unicodedata
from collections import Counter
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


def _words(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", text))


@lru_cache
def _aliases() -> dict[str, set[str]]:
    """Noms qui désignent sans ambiguïté un équipement du catalogue -> documents correspondants."""
    docs = [d for d in load_catalogue().values() if "(general)" not in d.modele]
    makers = Counter(d.fabricant for d in load_catalogue().values())
    found: list[tuple[str, str]] = []
    for d in docs:
        if makers[d.fabricant] == 1:
            found.append((_words(d.fabricant), d.document_id))
        for name in re.split(r" / | - ", d.modele):
            name = _words(name).removeprefix("controleur ")
            if name.startswith("compresseur"):  # trop générique pour identifier une machine
                continue
            found.append((name, d.document_id))
            first = name.split()[0]
            if len(first) >= 4 and any(c.isdigit() for c in first):
                found.append((first, d.document_id))
    # Premier mot seul (« CronoLine ») s'il n'appartient qu'à un seul document.
    firsts = {(n.split()[0], i) for n, i in found if len(n.split()[0]) >= 5}
    count = Counter(n for n, _ in firsts)
    found += [(n, i) for n, i in firsts if count[n] == 1]
    out: dict[str, set[str]] = {}
    for n, i in found:
        out.setdefault(n, set()).add(i)
    return out


def named_documents(question: str) -> list[str]:
    """Documents de l'équipement nommé dans la question, sur tout le catalogue ; liste vide si aucun.
    Le filtre d'accès s'applique ensuite : un équipement non autorisé ne donne donc aucun résultat."""
    q = f" {_words(question)} "
    return sorted({i for name, ids in _aliases().items() if f" {name} " in q for i in ids})


class Equipment(BaseModel):
    """Équipement fictif du parc de démonstration, rattaché à un vrai manuel."""

    equipment_id: str
    nom: str
    famille: str
    document_id: str
    site: str
    type: str = ""
    figure: str = ""  # figure du manuel montrée dans l'interface

    def visible_to(self, groups: list[str]) -> bool:
        return bool(set(groups) & set(FAMILY_GROUPS[self.famille]))


@lru_cache
def load_equipment() -> dict[str, Equipment]:
    with (ROOT / "corpus" / "equipements.csv").open(encoding="utf-8") as f:
        return {r["equipment_id"]: Equipment(**r) for r in csv.DictReader(f, delimiter=";")}


def named_equipment(question: str) -> str | None:
    """Identifiant cité dans la question, par exemple « POMPE-01 » ou « comp 2 »."""
    m = re.search(r"\b(pompe|comp)[\s_-]?0?(\d)\b", question, re.I)
    eid = f"{m.group(1).upper()}-0{m.group(2)}" if m else ""
    return eid if eid in load_equipment() else None
