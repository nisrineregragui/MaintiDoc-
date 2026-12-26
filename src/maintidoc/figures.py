"""Repère les figures et schémas d'un PDF (images et dessins vectoriels) et les enregistre en PNG."""
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pymupdf

CAPTION = re.compile(r"^\s*(?:fig(?:ure)?|sch[ée]ma|ill(?:ustration)?|abb)\b[\s.:°n]*\d*", re.I)
DPI = 130
MAX_SIDE = 1100


@dataclass
class Figure:
    page: int
    number: int
    bbox: tuple[float, float, float, float]
    caption: str
    context: str
    path: str


def _regions(page: pymupdf.Page) -> list[pymupdf.Rect]:
    """Zones graphiques : images insérées et groupes de traits, fusionnés quand ils se touchent."""
    area = abs(page.rect)
    rects = [pymupdf.Rect(i["bbox"]) & page.rect for i in page.get_image_info()]
    try:
        rects += [r & page.rect for r in page.cluster_drawings(x_tolerance=8, y_tolerance=8)]
    except Exception:  # dessin illisible : on garde les images insérées
        pass
    rects = [r for r in rects if not r.is_empty and r.width > 15 and r.height > 15 and abs(r) < 0.9 * area]
    merged = True
    while merged:
        merged = False
        for i, a in enumerate(rects):
            j = next((j for j in range(i + 1, len(rects)) if (a + (-6, -6, 6, 6)).intersects(rects[j])), None)
            if j is not None:
                rects[i] = a | rects.pop(j)
                merged = True
                break
    return [r for r in rects if abs(r) > 0.035 * area and min(r.width, r.height) > 60]


def _is_table(page: pymupdf.Page, r: pymupdf.Rect, drawings: list[dict]) -> bool:
    """Vrai pour un tableau ou un encadré, déjà couverts par l'index de texte : que des traits droits
    horizontaux ou verticaux, du texte, et presque aucune image."""
    words = page.get_text("words", clip=r)
    if sum((w[2] - w[0]) * (w[3] - w[1]) for w in words) > 0.22 * abs(r):
        return True
    if sum(abs(pymupdf.Rect(i["bbox"]) & r) for i in page.get_image_info()) > 0.25 * abs(r):
        return False
    slanted = 0
    for d in drawings:
        if pymupdf.Rect(d["rect"]).intersects(r):
            for item in d["items"]:
                if item[0] == "c" or (item[0] == "l" and abs(item[1][0] - item[2][0]) > 1 and abs(item[1][1] - item[2][1]) > 1):
                    slanted += 1
    return slanted < 3


def _is_blank(pix: pymupdf.Pixmap) -> bool:
    """Vrai pour un aplat, un filet ou un cadre vide."""
    gray = pymupdf.Pixmap(pymupdf.csGRAY, pix) if pix.n > 1 else pix
    data = gray.samples[::7]
    return Counter(data).most_common(1)[0][1] > 0.985 * len(data)


def _texts(page: pymupdf.Page, r: pymupdf.Rect) -> tuple[str, str]:
    """Légende (« Figure 3 ... ») et texte voisin, au-dessus et au-dessous de la figure."""
    near = []
    for b in page.get_text("blocks"):
        if b[6] != 0:
            continue
        box, text = pymupdf.Rect(b[:4]), " ".join(b[4].split())
        gap = max(box.y0 - r.y1, r.y0 - box.y1, 0) + max(box.x0 - r.x1, r.x0 - box.x1, 0)
        if text and gap < 110:
            near.append((gap, text))
    near.sort()
    caption = next((t for g, t in near if CAPTION.match(t) and g < 60), "")[:250]
    return caption, " | ".join(t[:220] for _, t in near if t != caption)[:700]


def extract_figures(pdf: Path, out: Path) -> list[Figure]:
    found = []
    with pymupdf.open(pdf) as d:
        for page in d:
            regions = _regions(page)
            drawings = page.get_cdrawings() if regions else []
            for r in regions:
                if not _is_table(page, r, drawings):
                    found.append((page.number, r))
        # Logo ou décor : même emplacement et même taille sur plus de 3 pages.
        seen = Counter(tuple(round(v / 5) for v in r) for _, r in found)
        figures, per_page = [], Counter()
        for number, r in found:
            if seen[tuple(round(v / 5) for v in r)] > 3:
                continue
            page = d[number]
            clip = (r + (-14, -14, 14, 14)) & page.rect  # marge pour garder les repères au bord
            zoom = min(DPI / 72, MAX_SIDE / max(clip.width, clip.height))
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
            if _is_blank(pix):
                continue
            per_page[number] += 1
            name = f"{pdf.stem}_p{number + 1}_f{per_page[number]}"
            pix.save(out / f"{name}.png")
            caption, context = _texts(page, r)
            figures.append(Figure(number + 1, per_page[number], tuple(round(v, 1) for v in r), caption, context, f"{name}.png"))
    return figures
