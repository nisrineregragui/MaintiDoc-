"""Extraction du texte page par page, avec OCR local si le texte est absent ou illisible."""
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pymupdf

COMMON = re.compile(
    r"\b(le|la|les|de|des|du|un|une|est|et|pour|avec|dans|sur|ou|en|the|and|of|is|for|to|in|on|with|or|a)\b", re.I
)
_ocr = None


@dataclass
class Page:
    number: int  # numéro physique dans le PDF, à partir de 1
    text: str
    method: str  # "texte", "ocr" ou "vide"


def is_garbled(text: str) -> bool:
    """Vrai si la police est mal encodée : caractères de contrôle, ou presque aucun mot courant."""
    odd = sum(ch == "\ufffd" or (ord(ch) < 32 and ch not in "\n\t\r") for ch in text)
    if odd > max(5, len(text) * 0.02):
        return True
    prose = [w for w in text.split() if len(w) > 1 and any(c.isalpha() for c in w)]
    long_words = sum(len(w) > 25 for w in prose)
    return len(prose) > 40 and len(COMMON.findall(text)) < len(prose) * 0.03 and long_words > 3


def column_gutter(page: pymupdf.Page) -> float | None:
    """Position de la gouttière si la page est en deux colonnes de prose, sinon None.

    Un tableau réglé (traits horizontaux traversant le centre) reste lu ligne par ligne.
    """
    w, h = page.rect.width, page.rect.height
    words = [x for x in page.get_text("words") if h * 0.1 < x[1] < h * 0.92]
    if len(words) < 120:
        return None
    best = min((sum(x[0] < g < x[2] for x in words), abs(g - w / 2), g) for g in range(int(w * 0.42), int(w * 0.58), 3))
    crossing, _, g = best
    left = sum(x[2] <= g for x in words)
    if crossing > len(words) * 0.02 or not 0.25 < left / len(words) < 0.75:
        return None
    rules = sum(d["rect"].x0 < g - 30 and d["rect"].x1 > g + 30 and d["rect"].height < 3
                and h * 0.12 < d["rect"].y0 < h * 0.9 for d in page.get_drawings())
    return None if rules >= 3 else float(g)


def read_text(page: pymupdf.Page) -> str:
    g = column_gutter(page)
    if g is None:
        return page.get_text(sort=True)
    r = page.rect
    halves = (pymupdf.Rect(r.x0, r.y0, g, r.y1), pymupdf.Rect(g, r.y0, r.x1, r.y1))
    return "\n\n".join(page.get_text(clip=c, sort=True) for c in halves)


def ocr_page(page: pymupdf.Page) -> str:
    global _ocr
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR

        _ocr = RapidOCR()
    pix = page.get_pixmap(dpi=170, colorspace=pymupdf.csRGB)
    result, _ = _ocr(pix.tobytes("png"))
    return "\n".join(line[1] for line in result or [])


def clean(text: str) -> str:
    text = text.replace("\u00ad", "").replace("\xa0", " ")
    for bad, good in {"¿": "fi", "\u1087": "ff", "\u1088": "ffi", "ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff"}.items():
        text = text.replace(bad, good)
    text = re.sub(r"(?<=[a-zé])À(?=[a-z])", "fl", text)
    text = "".join(ch for ch in text if ord(ch) >= 32 or ch in "\n\t")
    text = re.sub(r"\.(\s?\.){3,}", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\s*\n\s*\n\s*", "\n\n", text).strip()


def drop_repeated_lines(pages: list[Page]) -> None:
    """Retire les en-têtes et pieds répétés sur plus de la moitié des pages."""
    if len(pages) < 6:
        return
    seen = Counter(line for p in pages for line in {x.strip() for x in p.text.splitlines()} if line)
    repeated = {line for line, n in seen.items() if n > len(pages) * 0.5}
    for p in pages:
        p.text = "\n".join(x for x in p.text.splitlines() if x.strip() not in repeated)


def extract_pages(path: Path) -> list[Page]:
    pages = []
    with pymupdf.open(path) as pdf:
        for i, page in enumerate(pdf, 1):
            text, method = read_text(page), "texte"
            sparse = len(text.strip()) < 50 and bool(page.get_images() or page.get_drawings())
            if sparse or is_garbled(text):
                text = ocr_page(page)
                method = "ocr" if len(text.strip()) >= 50 else "vide"
            pages.append(Page(i, clean(text), method))
    drop_repeated_lines(pages)
    for p in pages:
        p.text = clean(p.text)
    return pages
