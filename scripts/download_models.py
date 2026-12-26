"""Télécharge les modèles de l'étape 2 dans data/models, à des versions figées dans corpus/modeles.json."""
import json
import os

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # le transport Xet reste bloqué sur certains réseaux

from huggingface_hub import HfApi, snapshot_download

from maintidoc.config import ROOT

MODELS = {
    "clip-image": ("sentence-transformers/clip-ViT-B-32", ["*.json", "*.txt", "0_CLIPModel/model.safetensors"]),
    "clip-texte": ("sentence-transformers/clip-ViT-B-32-multilingual-v1",
                   ["*.json", "*.txt", "model.safetensors", "1_Pooling/*", "2_Dense/*"]),
    "reranker": ("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", ["*.json", "model.safetensors", "sentencepiece.bpe.model"]),
}
LOCK = ROOT / "corpus" / "modeles.json"


def main() -> None:
    lock = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}
    for name, (repo, patterns) in MODELS.items():
        rev = lock.get(name, {}).get("revision") or HfApi().model_info(repo, token=False).sha
        snapshot_download(repo, revision=rev, allow_patterns=patterns, ignore_patterns=["onnx/*", "openvino/*"],
                          local_dir=ROOT / "data" / "models" / name, max_workers=2, token=False)
        lock[name] = {"depot": repo, "revision": rev}
        LOCK.write_text(json.dumps(lock, indent=1), encoding="utf-8")
        print("ok", name, rev[:8], flush=True)


if __name__ == "__main__":
    main()
