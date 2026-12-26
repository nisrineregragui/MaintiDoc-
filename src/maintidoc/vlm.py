"""Description d'une photo par un modèle vision-langage (Qwen2.5-VL, processeur seul).

Le résultat est seulement affiché : il ne choisit pas l'équipement, ne lance aucune recherche et ne crée aucun ticket."""
import base64
import io
import threading
import time

import httpx
import yaml
from PIL import Image, ImageStat

from .config import ROOT, Settings
from .schemas import PhotoDescription, VisualDescription

_lock = threading.Lock()


class Busy(RuntimeError):
    pass


class Empty(ValueError):
    pass


def describe(photo: Image.Image, s: Settings) -> PhotoDescription:
    if ImageStat.Stat(photo.convert("L")).stddev[0] < 5:  # sur une image unie, le modèle invente des objets
        raise Empty
    if not _lock.acquire(blocking=False):  # une seule à la fois : le modèle occupe plusieurs Go de mémoire
        raise Busy
    try:
        t0 = time.perf_counter()
        cfg = yaml.safe_load((ROOT / "prompts" / "visual_analysis_v1.yaml").read_text(encoding="utf-8"))
        small = photo.copy()
        small.thumbnail((s.vlm_side, s.vlm_side))
        buf = io.BytesIO()
        small.save(buf, "JPEG", quality=90)
        r = httpx.post(f"{s.ollama_url}/api/chat", timeout=s.vlm_timeout_s, json={
            "model": s.vlm_model, "stream": False, "keep_alive": "2m", "format": VisualDescription.model_json_schema(),
            "options": {"num_gpu": s.gpu_layers, "temperature": 0, "num_ctx": 2048, "num_predict": 300, "repeat_penalty": 1.15},
            "messages": [{"role": "system", "content": cfg["system"]},
                         {"role": "user", "content": cfg["human"], "images": [base64.b64encode(buf.getvalue()).decode()]}]})
        r.raise_for_status()
        seen = VisualDescription.model_validate_json(r.json()["message"]["content"])
        return PhotoDescription(**seen.model_dump(), trace={"model": s.vlm_model, "prompt": cfg["version"],
                                                           "total_s": round(time.perf_counter() - t0, 1)})
    finally:
        _lock.release()
