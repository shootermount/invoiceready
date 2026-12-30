"""Name-similarity features. The model sees similarities only, never the names themselves."""
from rapidfuzz import fuzz
from rapidfuzz.distance import JaroWinkler

from ..names import normalize, normalize_ar, split_name

FEATURES = ["ratio", "token_sort", "token_set", "partial", "jaro_winkler", "brand_sim",
            "activity_sim", "activity_one_sided", "legal_conflict", "length_diff", "arabic_sim", "arabic_missing"]


def pair_features(a_en: str, b_en: str, a_ar: str = "", b_ar: str = "") -> list[float]:
    a, b = normalize(a_en), normalize(b_en)
    (brand_a, act_a, legal_a), (brand_b, act_b, legal_b) = split_name(a_en), split_name(b_en)
    core_a, core_b = f"{brand_a} {act_a}".strip(), f"{brand_b} {act_b}".strip()
    one_sided = bool(act_a) != bool(act_b)
    ar_a, ar_b = normalize_ar(a_ar), normalize_ar(b_ar)
    ar_missing = not (ar_a and ar_b)
    token_sort = fuzz.token_sort_ratio(core_a, core_b) / 100
    return [
        fuzz.ratio(a, b) / 100,
        token_sort,
        fuzz.token_set_ratio(core_a, core_b) / 100,
        fuzz.partial_ratio(core_a, core_b) / 100,
        JaroWinkler.similarity(core_a, core_b),
        # Spaces are removed so that "Zarimon Star" and "Zarimonstar" still match.
        fuzz.ratio(brand_a.replace(" ", ""), brand_b.replace(" ", "")) / 100,
        0.5 if one_sided else (fuzz.token_sort_ratio(act_a, act_b) / 100 if act_a else 1.0),
        float(one_sided),
        float(bool(legal_a and legal_b and legal_a != legal_b)),
        abs(len(core_a) - len(core_b)) / max(len(core_a), len(core_b), 1),
        token_sort if ar_missing else fuzz.token_sort_ratio(ar_a, ar_b) / 100,
        float(ar_missing),
    ]


def baseline_score(a_en: str, b_en: str) -> float:
    """The simple alternative: one rapidfuzz score on the same normalised names."""
    return fuzz.token_sort_ratio(normalize(a_en), normalize(b_en)) / 100
