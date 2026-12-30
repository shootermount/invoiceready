"""Fast candidate search: nearest names by character n-grams instead of comparing all pairs."""
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import NearestNeighbors


def nearest_names(names: list[str], k: int) -> np.ndarray:
    """Row i holds indexes of the names most similar to name i (row may include i itself)."""
    vectors = TfidfVectorizer(analyzer="char", ngram_range=(2, 3)).fit_transform(names)
    k = min(k + 1, len(names))
    return NearestNeighbors(n_neighbors=k, metric="cosine", algorithm="brute").fit(vectors) \
        .kneighbors(vectors, return_distance=False)
