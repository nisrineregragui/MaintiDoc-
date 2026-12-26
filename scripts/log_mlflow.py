"""Enregistre dans MLflow les versions et les mesures déjà produites dans data/eval.

Voir les résultats : pip install mlflow, puis mlflow ui --backend-store-uri data/mlruns"""
import json
import os
import re
import subprocess

os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")
import mlflow

from maintidoc.config import ROOT, get_settings
from maintidoc.rag import RagService


def read(name: str):
    path = ROOT / "data" / "eval" / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def clean(key: str) -> str:
    """MLflow refuse certains caractères : « nDCG@5 » devient « nDCG_at_5 »."""
    return re.sub(r"[^\w./ -]", "_", key.replace("@", "_at_"))


def main() -> None:
    s = get_settings()
    mlflow.set_tracking_uri((ROOT / "data" / "mlruns").as_uri())
    mlflow.set_experiment("maintidoc")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    models = json.loads((ROOT / "corpus" / "modeles.json").read_text(encoding="utf-8"))
    common = {"llm": s.llm_model, "vlm": s.vlm_model, "embeddings": s.embed_model, "index_texte": s.collection, "index_figures": s.figures_collection,
              "prompt": RagService(s).prompt_version, "top_k": s.top_k, "reranker": s.reranker, "gpu_layers": s.gpu_layers, "commit": commit,
              **{f"modele_{k}": v["revision"][:8] for k, v in models.items()}}
    runs = {"recherche texte": {k: v for k, v in read("retrieval.json").items()}}
    runs |= {f"figures {k}": v for k, v in read("figures.json").items()}
    runs |= read("reranker.json")
    bilan = read("scenarios_bilan.json")
    if bilan:
        runs["scenarios"] = {f"{c}_{k}": v for c, d in bilan.items() for k, v in d.items()}
    for name, metrics in runs.items():
        with mlflow.start_run(run_name=name):
            mlflow.log_params(common)
            mlflow.log_metrics({clean(k): float(v) for k, v in metrics.items() if isinstance(v, (int, float))})
    print(len(runs), "series enregistrees dans data/mlruns")


if __name__ == "__main__":
    main()
