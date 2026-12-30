"""Train the duplicate model and compare it with a rapidfuzz threshold.

    python -m backend.ml.train

Companies are split into train and test BEFORE pairs are built, in whole families of similar
names, so no company (or its lookalike) is present on both sides.
"""
import json
import random
import sys
import warnings
from datetime import datetime, timezone

import joblib
import numpy as np
import sklearn
from rapidfuzz import fuzz
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..config import ARTIFACTS_DIR
from ..names import normalize
from ..synth_names import distort, distort_ar, make_family
from ..trade_names import load_trade_names
from .candidates import nearest_names
from .features import FEATURES, baseline_score, pair_features

SEED = 42
NOTE = ("Metrics on synthetic distortions of company names, not on real-world duplicates. "
        "Real performance will differ.")


def build_companies(seed: int = SEED, families: int = 700) -> tuple[list[dict], str]:
    """Companies with a family id. Real trade names if available, otherwise fictional."""
    real = load_trade_names()
    if real:
        # Names sharing the first word belong to one family and stay in the same split.
        return [{"en": en, "ar": ar, "family": (normalize(en).split() or [en])[0]} for en, ar in real], \
            "Dubai Pulse trade names"
    rng = random.Random(seed)
    companies, seen = [], set()
    for family in range(families):
        for en, ar in make_family(rng, rng.choice([1, 2, 3, 4])):
            if en not in seen:
                seen.add(en)
                companies.append({"en": en, "ar": ar, "family": str(family)})
    return companies, "fictional names"


def split_companies(companies: list[dict], seed: int = SEED, test_share: float = 0.3):
    families = sorted({c["family"] for c in companies})
    random.Random(seed).shuffle(families)
    test = set(families[: int(len(families) * test_share)])
    return [c for c in companies if c["family"] not in test], [c for c in companies if c["family"] in test]


def build_pairs(companies: list[dict], seed: int) -> list[dict]:
    """Positives = distorted copies. Negatives = lookalikes from the same split plus a few random."""
    rng = random.Random(seed)
    pairs, used = [], set()

    def add(a, b_en, b_ar, label, kind):
        pairs.append({"a": a["en"], "a_ar": a["ar"], "b": b_en, "b_ar": b_ar,
                      "label": label, "kind": kind, "group": a["family"]})

    def add_negative(i, j, kind):
        key = (min(i, j), max(i, j))
        a, b = companies[i], companies[j]
        if i != j and key not in used and normalize(a["en"]) != normalize(b["en"]):
            used.add(key)
            # Negatives get the same noise as positives; otherwise "clean" or "has Arabic"
            # would give the label away.
            b_en = distort(b["en"], rng) if rng.random() < 0.7 else b["en"]
            add(a, b_en, distort_ar(b["ar"], rng), 0, kind)

    by_family: dict[str, list[int]] = {}
    for i, c in enumerate(companies):
        by_family.setdefault(c["family"], []).append(i)
    names = [normalize(c["en"]) for c in companies]
    nearest = nearest_names(names, 3)

    for i, c in enumerate(companies):
        for _ in range(2):
            add(c, distort(c["en"], rng), distort_ar(c["ar"], rng), 1, "distorted copy")
        siblings = [j for j in by_family[c["family"]] if j != i]
        for j in rng.sample(siblings, min(2, len(siblings))):
            add_negative(i, j, "hard negative")
        closest = max((int(j) for j in nearest[i] if j != i),
                      key=lambda j: fuzz.token_sort_ratio(names[i], names[j]))
        add_negative(i, closest, "hard negative")
        add_negative(i, rng.randrange(len(companies)), "random negative")
    return pairs


def featurize(pairs: list[dict]) -> np.ndarray:
    return np.array([pair_features(p["a"], p["b"], p["a_ar"], p["b_ar"]) for p in pairs])


def best_threshold(y, scores) -> float:
    grid = np.round(np.arange(0.30, 0.991, 0.01), 2)
    f1 = [precision_recall_fscore_support(y, scores >= t, average="binary", zero_division=0)[2] for t in grid]
    return float(grid[int(np.argmax(f1))])


def evaluate(y, scores, threshold, hard) -> dict:
    pred = scores >= threshold
    precision, recall, f1, _ = precision_recall_fscore_support(y, pred, average="binary", zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {"threshold": threshold, "precision": round(float(precision), 4), "recall": round(float(recall), 4),
            "f1": round(float(f1), 4), "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
            "hard_negative_error_rate": round(float(pred[hard].mean()), 4)}


def train(seed: int = SEED, save: bool = True) -> dict:
    companies, source = build_companies(seed)
    train_c, test_c = split_companies(companies, seed)
    train_p, test_p = build_pairs(train_c, seed), build_pairs(test_c, seed + 1)
    x_train, x_test = featurize(train_p), featurize(test_p)
    y_train, y_test = (np.array([p["label"] for p in ps]) for ps in (train_p, test_p))
    hard = np.array([p["kind"] == "hard negative" for p in test_p])

    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    # Both thresholds are tuned on the training companies only.
    oof = cross_val_predict(model, x_train, y_train, groups=[p["group"] for p in train_p],
                            cv=GroupKFold(5), method="predict_proba")[:, 1]
    threshold = best_threshold(y_train, oof)
    base_threshold = best_threshold(y_train, np.array([baseline_score(p["a"], p["b"]) for p in train_p]))
    model.fit(x_train, y_train)

    metrics = {
        "note": NOTE, "source": source, "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "train": {"companies": len(train_c), "pairs": len(train_p), "positives": int(y_train.sum())},
        "test": {"companies": len(test_c), "pairs": len(test_p), "positives": int(y_test.sum()),
                 "hard_negatives": int(hard.sum())},
        "model": evaluate(y_test, model.predict_proba(x_test)[:, 1], threshold, hard),
        "baseline": evaluate(y_test, np.array([baseline_score(p["a"], p["b"]) for p in test_p]),
                             base_threshold, hard),
        "coefficients": dict(zip(FEATURES, (round(float(c), 3) for c in model[-1].coef_[0]))),
    }
    if save:
        ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump({"model": model, "threshold": threshold, "features": FEATURES,
                     "sklearn": sklearn.__version__}, ARTIFACTS_DIR / "model.joblib")
        (ARTIFACTS_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    warnings.filterwarnings("ignore", category=FutureWarning)
    m = train()
    print(f"Source: {m['source']} | train {m['train']} | test {m['test']}")
    print(f"{'':22}{'precision':>10}{'recall':>10}{'F1':>10}{'hard-neg errors':>18}{'threshold':>11}")
    for key, label in (("model", "LogisticRegression"), ("baseline", "rapidfuzz threshold")):
        r = m[key]
        print(f"{label:22}{r['precision']:>10.3f}{r['recall']:>10.3f}{r['f1']:>10.3f}"
              f"{r['hard_negative_error_rate']:>18.3f}{r['threshold']:>11.2f}")
    print(NOTE)


if __name__ == "__main__":
    main()
