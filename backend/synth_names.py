"""Fictional company names built from invented syllables, plus realistic distortions."""
import random

from .names import ACTIVITIES, LEGAL_FORMS

SYLLABLES = [
    ("za", "زا"), ("ri", "ري"), ("mo", "مو"), ("ka", "كا"), ("lu", "لو"), ("ve", "في"), ("no", "نو"),
    ("ta", "تا"), ("shi", "شي"), ("ra", "را"), ("do", "دو"), ("fa", "فا"), ("mi", "مي"), ("ju", "جو"),
    ("ba", "با"), ("ne", "ني"), ("so", "سو"), ("qa", "قا"), ("li", "لي"), ("hu", "هو"), ("wa", "وا"),
    ("ye", "ي"), ("gha", "غا"), ("du", "دو"),
]
ENDINGS = [("n", "ن"), ("r", "ر"), ("x", "كس"), ("l", "ل"), ("m", "م"), ("", "")]
SECOND = [("Star", "ستار"), ("Gulf", "الخليج"), ("Palm", "النخلة"), ("Bridge", "الجسر"),
          ("Line", "لاين"), ("Point", "بوينت")]


def make_brand(rng: random.Random) -> tuple[list[int], int]:
    return [rng.randrange(len(SYLLABLES)) for _ in range(3)], rng.randrange(len(ENDINGS))


def render_brand(brand: tuple[list[int], int]) -> tuple[str, str]:
    syllables, ending = brand
    en = "".join(SYLLABLES[i][0] for i in syllables) + ENDINGS[ending][0]
    ar = "".join(SYLLABLES[i][1] for i in syllables) + ENDINGS[ending][1]
    return en.capitalize(), ar


def make_family(rng: random.Random, size: int) -> list[tuple[str, str]]:
    """Different companies with confusingly similar names (same or near-identical brand)."""
    brand = make_brand(rng)
    second = rng.choice(SECOND) if rng.random() < 0.35 else None
    companies = []
    for i, activity in enumerate(rng.sample(list(ACTIVITIES), size)):
        syllables, ending = list(brand[0]), brand[1]
        if i and rng.random() < 0.35:  # one syllable differs: "Zarimon" vs "Zakamon"
            syllables[rng.randrange(3)] = rng.randrange(len(SYLLABLES))
            activity = rng.choice(list(ACTIVITIES))
        en, ar = render_brand((syllables, ending))
        legal = rng.choices(list(LEGAL_FORMS), weights=[8, 1, 1])[0]
        extra_en, extra_ar = (f" {second[0]}", f" {second[1]}") if second else ("", "")
        companies.append((f"{en}{extra_en} {activity} {legal}",
                          f"{ar}{extra_ar} {ACTIVITIES[activity]} {LEGAL_FORMS[legal]}"))
    return list(dict.fromkeys(companies))


def _typo(word: str, rng: random.Random, letters: str = "aeioustnr") -> str:
    if len(word) < 4:
        return word
    i = rng.randrange(1, len(word) - 1)
    kind = rng.choice(["swap", "drop", "double", "replace"])
    if kind == "swap":
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    if kind == "drop":
        return word[:i] + word[i + 1:]
    if kind == "double":
        return word[:i] + word[i] + word[i:]
    return word[:i] + rng.choice(letters) + word[i + 1:]


ABBREVIATE = {"Trading": ["Trdg", "Tr."], "Contracting": ["Cont.", "Contr"], "General": ["Gen."],
              "Services": ["Svcs", "Serv."], "Maintenance": ["Maint."], "Building": ["Bldg"],
              "International": ["Intl"], "Equipment": ["Equip."], "Technical": ["Tech."]}


def distort(name: str, rng: random.Random) -> str:
    """The same company typed differently: legal form, typos, word order, abbreviations."""
    original = name
    for _ in range(10):
        words = original.split()
        legal = words.pop() if words[-1].upper().replace(".", "") in LEGAL_FORMS else ""
        for op in rng.sample(["legal", "typo", "order", "abbr", "space", "case"], rng.choice([1, 2, 2, 3])):
            if op == "legal" and legal:
                legal = rng.choice([".".join(legal), ".".join(legal) + ".", " ".join(legal), "", legal.lower()])
            elif op == "typo":
                i = rng.randrange(len(words))
                words[i] = _typo(words[i], rng)
            elif op == "order" and len(words) > 1:
                i = rng.randrange(1, len(words))
                words = words[i:] + words[:i]
            elif op == "abbr":
                # Known abbreviations, or an arbitrary truncation the normaliser cannot undo.
                for i in range(1, len(words)):
                    options = ABBREVIATE.get(words[i], [])
                    if len(words[i]) > 6:
                        options = options + [words[i][: rng.randint(4, 6)]]
                    if options:
                        words[i] = rng.choice(options)
                        break
            elif op == "space" and len(words) > 1:
                words[0:2] = [words[0] + words[1].lower()]
            elif op == "case":
                words = [w.upper() for w in words]
        result = " ".join([*words, legal]).strip()
        if result != original:
            return result
    return original + "."


def distort_ar(name: str, rng: random.Random) -> str:
    """Arabic noise: missing name, spelling variants, dropped legal form, typos."""
    if rng.random() < 0.3:
        return ""
    if rng.random() < 0.5:
        name = name.replace("ة", "ه").replace("إ", "ا")
    if rng.random() < 0.4 and len(name.split()) > 2:
        name = " ".join(name.split()[:-1])
    if rng.random() < 0.6:  # transliterations of an invented brand vary a lot
        words = name.split()
        for i in rng.sample(range(len(words)), min(2, len(words))):
            words[i] = _typo(words[i], rng, "اويرنلمت")
        name = " ".join(words)
    return name
