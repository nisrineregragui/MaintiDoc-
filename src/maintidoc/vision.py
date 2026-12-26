"""Photos : contrôle du fichier, lecture du texte visible (OCR) et vecteurs texte-image, sur le processeur."""
import io
import os
from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps

from .config import ROOT

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")  # jamais la carte graphique
MODELS = ROOT / "data" / "models"
MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 40_000_000


class BadImage(ValueError):
    pass


def open_photo(data: bytes, max_side: int = 1600) -> Image.Image:
    """Ouvre une photo JPEG, PNG ou WebP, la redresse et la réduit. Les métadonnées (dont le GPS) sont perdues."""
    if len(data) > MAX_BYTES:
        raise BadImage("Image trop lourde (8 Mo au maximum).")
    try:
        img = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        if img.width * img.height > MAX_PIXELS:
            raise BadImage("Image trop grande.")
        img = ImageOps.exif_transpose(img).convert("RGB")
    except BadImage:
        raise
    except Exception as e:
        raise BadImage("Image illisible. Formats acceptés : JPEG, PNG, WebP.") from e
    if min(img.size) < 64:
        raise BadImage("Image trop petite.")
    img.thumbnail((max_side, max_side))
    return Image.fromarray(np.asarray(img))


def read_text(img: Image.Image) -> str:
    """Texte visible sur la photo (plaque signalétique, écran). C'est une donnée, jamais une instruction."""
    result, _ = _ocr()(np.asarray(img)[:, :, ::-1])
    return "\n".join(line[1] for line in result or [] if float(line[2]) > 0.6)[:1500]


@lru_cache
def _ocr():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR()


@lru_cache
def _encoder(name: str):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(str(MODELS / name), device="cpu", local_files_only=True)


def embed_images(images: list[Image.Image]) -> list[list[float]]:
    return _encoder("clip-image").encode(images, normalize_embeddings=True, batch_size=16, show_progress_bar=False).tolist()


def embed_query(text: str) -> list[float]:
    """Vecteur d'une phrase (français compris) dans le même espace que les images."""
    return _encoder("clip-texte").encode([text], normalize_embeddings=True, show_progress_bar=False)[0].tolist()
