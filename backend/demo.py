"""Deterministic synthetic demo data: 100 customers, exactly 20 with problems.

Company names are invented. TRNs start with 999, a prefix used here only for fake numbers.
`python -m backend.demo` rewrites the files in data/sample/.
"""
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

import pandas as pd

from .config import SAMPLE_DIR
from .synth_names import distort, make_family

CUSTOMER_FIELDS = ["customer_id", "name_en", "name_ar", "trn", "tin", "country_code", "emirate", "city",
                   "address", "email"]
INVOICE_FIELDS = ["invoice_number", "customer_id", "issue_date", "currency", "subtotal", "vat", "total"]
CITIES = [("Dubai", "Dubai"), ("Dubai", "Dubai"), ("Abu Dhabi", "Abu Dhabi"), ("Abu Dhabi", "Al Ain"),
          ("Sharjah", "Sharjah"), ("Ajman", "Ajman"), ("Ras Al Khaimah", "Ras Al Khaimah"),
          ("Fujairah", "Fujairah"), ("Umm Al Quwain", "Umm Al Quwain")]

# (corrupted fields, how the simulated customer behaves). "inv:" marks invoice fields.
PROBLEMS = [
    ({"trn": ""}, "complete"),
    ({"trn": "short"}, "complete"),
    ({"trn": "letter"}, "typo_then_complete"),
    ({"tin": "mismatch"}, "complete"),
    ({"tin": ""}, "complete"),
    ({"country_code": "UAE"}, "complete"),
    ({"address": "", "city": ""}, "partial_then_complete"),
    ({"inv:total": "mismatch"}, "complete"),
    ({"inv:total": "mismatch", "country_code": ""}, "partial_then_complete"),
    ({"inv:issue_date": ""}, "complete"),
    ({"inv:currency": "", "emirate": ""}, "complete"),
    ({"trn": "", "tin": ""}, "silent_then_complete"),
    ({"trn": "short", "address": ""}, "always_invalid"),
    ({"trn": "", "tin": ""}, "not_registered"),
    ({"address": ""}, "silent"),
]
DUPLICATE_PROBLEMS = [{"trn": "", "tin": ""}, {"trn": "short"}, {"address": ""}, {"country_code": "UAE"},
                      {"tin": "mismatch"}]


def _corrupt(row: dict, field: str, how: str) -> None:
    value = row[field]
    if how == "short":
        row[field] = value[:-1]
    elif how == "letter":
        row[field] = value[:12] + "O" + value[13:]
    elif how == "mismatch" and field == "tin":
        row[field] = value[:8] + value[9] + str((int(value[8]) + 1) % 10)
    elif how == "mismatch":
        row[field] = str(Decimal(value) + Decimal("90.00"))
    else:
        row[field] = how


@lru_cache
def generate_demo(seed: int = 42) -> dict:
    rng = random.Random(seed)
    names: list[tuple[str, str]] = []
    while len(names) < 95:
        names += [n for n in make_family(rng, rng.choice([1, 1, 1, 2])) if n not in names]
    names = names[:95]

    customers = []
    for i, (en, ar) in enumerate(names, 1):
        emirate, city = rng.choice(CITIES)
        trn = f"999{rng.randrange(10**7):07d}{rng.randrange(1000):03d}03"
        slug = en.split()[0].lower()
        customers.append({
            "customer_id": f"C{i:03d}", "name_en": en, "name_ar": ar, "trn": trn, "tin": trn[:10],
            "country_code": "AE", "emirate": emirate, "city": city,
            "address": f"Office {rng.randint(101, 2900)}, Sample Building {rng.randint(1, 80)}, Demo Street",
            "email": f"accounts@{slug}.example"})
    # Second entries of healthy customers, typed carelessly.
    originals = rng.sample(customers[30:], 5)
    duplicates = []
    for i, source in enumerate(originals, 96):
        duplicates.append(dict(source, customer_id=f"C{i:03d}", name_en=distort(source["name_en"], rng)))
    customers += duplicates

    invoices, number = [], 1001
    for c in customers:
        for _ in range(rng.randint(2, 4)):
            subtotal = Decimal(rng.randint(20_000, 5_000_000)) / 100
            vat = (subtotal * Decimal("0.05")).quantize(Decimal("0.01"), ROUND_HALF_UP)
            issued = date(2026, 9, 1) + timedelta(days=rng.randrange(90))
            invoices.append({"invoice_number": f"INV-{number}", "customer_id": c["customer_id"],
                             "issue_date": issued.isoformat(), "currency": "AED", "subtotal": f"{subtotal:.2f}",
                             "vat": f"{vat:.2f}", "total": f"{subtotal + vat:.2f}"})
            number += 1

    taken = {c["customer_id"] for c in originals}
    victims = rng.sample([c for c in customers[:95] if c["customer_id"] not in taken], len(PROBLEMS))
    plan = list(zip(victims, PROBLEMS)) + [(d, (p, "complete")) for d, p in zip(duplicates, DUPLICATE_PROBLEMS)]
    inbox = {}
    for customer, (problems, behaviour) in plan:
        cid = customer["customer_id"]
        own = [i for i in invoices if i["customer_id"] == cid]
        inbox[cid] = {"behaviour": behaviour, "name_en": customer["name_en"], "truth": dict(customer),
                      "invoices": {i["invoice_number"]: dict(i) for i in own}}
        for field, how in problems.items():
            if field.startswith("inv:"):
                _corrupt(own[0], field[4:], how)
            else:
                _corrupt(customer, field, how)
    return {"customers": customers, "invoices": invoices, "inbox": inbox,
            "duplicate_of": {d["customer_id"]: o["customer_id"] for d, o in zip(duplicates, originals)}}


def write_samples() -> None:
    data = generate_demo()
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    customers = pd.DataFrame(data["customers"], columns=CUSTOMER_FIELDS)
    invoices = pd.DataFrame(data["invoices"], columns=INVOICE_FIELDS)
    customers.to_csv(SAMPLE_DIR / "customers.csv", index=False, encoding="utf-8-sig")
    invoices.to_csv(SAMPLE_DIR / "invoices.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(SAMPLE_DIR / "demo_workbook.xlsx") as writer:
        customers.to_excel(writer, sheet_name="customers", index=False)
        invoices.to_excel(writer, sheet_name="invoices", index=False)


if __name__ == "__main__":
    write_samples()
    print(f"Sample files written to {SAMPLE_DIR}")
