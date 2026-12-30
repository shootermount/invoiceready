"""Load the trained model (training it first if the artifact is missing or incompatible)."""
import json
import threading

import joblib
import numpy as np
import sklearn

from ..config import ARTIFACTS_DIR
from .features import FEATURES, pair_features

_lock = threading.Lock()
_bundle: dict | None = None


def get_model() -> dict:
    global _bundle
    with _lock:
        if _bundle is None:
            path = ARTIFACTS_DIR / "model.joblib"
            bundle = joblib.load(path) if path.exists() else None
            if not bundle or bundle["features"] != FEATURES or bundle["sklearn"] != sklearn.__version__:
                from .train import train
                train()
                bundle = joblib.load(path)
            _bundle = bundle
        return _bundle


def get_metrics() -> dict:
    get_model()
    return json.loads((ARTIFACTS_DIR / "metrics.json").read_text(encoding="utf-8"))


def score_pairs(pairs: list[tuple[dict, dict]]) -> np.ndarray:
    if not pairs:
        return np.array([])
    x = np.array([pair_features(a["name_en"], b["name_en"], a["name_ar"], b["name_ar"]) for a, b in pairs])
    return get_model()["model"].predict_proba(x)[:, 1]
