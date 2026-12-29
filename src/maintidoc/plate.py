"""Lecture d'une plaque signalétique : texte OCR, champs reconnus et équipements correspondants."""
import re

from .catalogue import load_catalogue, load_equipment, named_documents

FIELDS = [
    ("Modèle", r"\btype\s*:?\s*([^\n]{2,40})"),
    ("N° de série", r"\b(?:no|n°|sn)\s*[.:]?\s*(\d[\d/ -]{3,})"),
    ("Débit (Q)", r"\bq\s*:?\s*([\d.,]+\s*(?:m3|m³|l)\s*/\s*(?:min|h|s))"),
    ("Hauteur (H)", r"(?:\b|/h)h\s*:?\s*([\d.,]+\s*m)\b"),
    ("Vitesse (n)", r"\bn\s*:?\s*(\d{3,5}\s*(?:1/min|rpm|tr/min))"),
]


def read_fields(text: str) -> list[dict]:
    """Seulement des valeurs écrites sur la plaque : un champ illisible n'est pas complété."""
    maker = next((d.fabricant for d in load_catalogue().values() if re.search(rf"\b{re.escape(d.fabricant)}\b", text, re.I)), None)
    found = [{"label": "Marque", "value": maker}] if maker else []
    return found + [{"label": label, "value": " ".join(m.group(1).split())} for label, rx in FIELDS if (m := re.search(rx, text, re.I))]


def identify(text: str, groups: list[str]) -> dict:
    docs = [i for i in named_documents(text) if load_catalogue()[i].visible_to(groups)]
    return {"text": text, "fields": read_fields(text), "document_ids": docs,
            "equipment_ids": [e.equipment_id for e in load_equipment().values() if e.document_id in docs and e.visible_to(groups)]}
