"""Company-name vocabulary and normalisation (shared by the generator and the ML features)."""
import re
from functools import lru_cache

from rapidfuzz import fuzz, process

# English word -> Arabic word
ACTIVITIES = {
    "General Trading": "للتجارة العامة",
    "Trading": "للتجارة",
    "Contracting": "للمقاولات",
    "Building Materials": "لمواد البناء",
    "Electronics": "للإلكترونيات",
    "Logistics": "للخدمات اللوجستية",
    "Technical Services": "للخدمات الفنية",
    "Cleaning Services": "لخدمات التنظيف",
    "Foodstuff Trading": "لتجارة المواد الغذائية",
    "Medical Equipment": "للمعدات الطبية",
    "Interior Design": "للتصميم الداخلي",
    "Furniture": "للأثاث",
    "Maintenance": "للصيانة",
    "Travel and Tourism": "للسفر والسياحة",
    "Printing": "للطباعة",
    "Transport": "للنقل",
    "Consultancy": "للاستشارات",
    "Industries": "للصناعات",
}
LEGAL_FORMS = {"LLC": "ذ.م.م", "FZE": "م.م.ح", "FZCO": "ش.م.ح"}

LEGAL_TOKENS = {"llc", "fze", "fzco", "fzllc", "establishment", "company", "limited"}
ABBREVIATIONS = {
    "trdg": "trading", "tr": "trading", "cont": "contracting", "contg": "contracting",
    "gen": "general", "intl": "international", "est": "establishment", "co": "company",
    "ltd": "limited", "svcs": "services", "serv": "services", "maint": "maintenance",
    "equip": "equipment", "bldg": "building", "tech": "technical", "ind": "industries",
}
ACTIVITY_TOKENS = sorted(
    {w.lower() for a in ACTIVITIES for w in a.split() if w != "and"}
    | {"international", "group", "services", "solutions", "restaurant", "cafe", "salon", "real",
       "estate", "properties", "investment", "decoration", "garage", "supermarket", "shipping"}
)


@lru_cache(maxsize=200_000)
def normalize(name: str) -> str:
    """Lower-case, strip punctuation, unify legal forms and common abbreviations."""
    text = (name or "").lower().replace("&", " and ")
    text = text.replace("limited liability company", "llc")
    text = re.sub(r"\bl[\s.]*l[\s.]*c\b\.?", "llc", text)
    text = re.sub(r"\bf[\s.]*z[\s.\-]*(?:llc)\b", "fzllc", text)
    text = re.sub(r"\bf\.\s*z\.\s*e\b\.?", "fze", text)
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(ABBREVIATIONS.get(t, t) for t in text.split())


@lru_cache(maxsize=200_000)
def _is_activity(token: str) -> bool:
    if len(token) < 4:
        return False
    return process.extractOne(token, ACTIVITY_TOKENS, scorer=fuzz.ratio, score_cutoff=82) is not None


@lru_cache(maxsize=200_000)
def split_name(name: str) -> tuple[str, str, str]:
    """Return (brand, activity, legal form) parts of a company name."""
    brand, activity, legal = [], [], []
    for token in normalize(name).split():
        if token in LEGAL_TOKENS:
            legal.append(token)
        elif _is_activity(token):
            activity.append(token)
        elif token != "and":
            brand.append(token)
    return " ".join(brand), " ".join(activity), " ".join(legal)


def normalize_ar(name: str) -> str:
    text = re.sub(r"[\u064b-\u0652\u0640]", "", name or "")
    text = re.sub("[أإآ]", "ا", text).replace("ة", "ه").replace("ى", "ي")
    text = re.sub(r"(ذ\.?\s*م\.?\s*م|م\.?\s*م\.?\s*ح|ش\.?\s*م\.?\s*ح)\.?", " ", text)
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())
