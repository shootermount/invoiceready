"""Simulated customer inbox for the sample data. Nothing is sent or received over a network.

The agent never reads the simulator's script; it only sees the reply text."""
import json

from . import db
from .validation import Issue

STYLES = [
    ("Hello,\n\nHere are the details you asked for:\n{}\n\nBest regards,\nAccounts department", ": "),
    ("Hi team,\n{}\nLet us know if you need anything else.", " is "),
    ("مرحبًا،\n\n{}\n\nمع التحية", ": "),
]
NAMES = {"trn": "TRN", "tin": "TIN", "address": "Address", "city": "City", "emirate": "Emirate",
         "country_code": "Country", "name_en": "Company name"}
NAMES_AR = {"trn": "رقم التسجيل الضريبي", "tin": "رقم التعريف الضريبي", "address": "العنوان", "city": "المدينة"}


def fetch_reply(con, cid: str, asked: list[Issue], attempt: int, numbers: dict[str, str]) -> tuple[str, str]:
    """Return (state, text) where state is 'reply', 'silent' or 'unavailable'."""
    row = db.one(con, "SELECT script FROM simulated_inbox WHERE customer_id=?", cid)
    if not row:
        return "unavailable", ""
    script = json.loads(row["script"])
    behaviour, truth = script["behaviour"], dict(script["truth"])
    first = attempt <= 1
    if behaviour == "silent" or (behaviour == "silent_then_complete" and first):
        return "silent", ""
    if behaviour == "not_registered":
        return "reply", "Hello,\n\nWe are not registered for VAT, so we cannot give you these numbers.\n\nRegards"
    if behaviour == "always_invalid" or (behaviour == "typo_then_complete" and first):
        truth["trn"] = truth["trn"][:-2]

    template, sep = STYLES[int("".join(filter(str.isdigit, cid)) or 0) % 3]
    labels = {**NAMES, **NAMES_AR} if sep == ": " and "مرحب" in template else NAMES
    lines = []
    for issue in asked:
        if issue.entity_type == "customer":
            fields = ["trn", "tin"] if issue.code == "tin_trn_mismatch" else [issue.field]
            for f in fields:
                value = "United Arab Emirates" if f == "country_code" else truth[f]
                if f == "trn" and len(value) == 15:  # people like to add spaces
                    value = f"{value[:3]} {value[3:7]} {value[7:11]} {value[11:]}"
                lines.append(f"{labels[f]}{sep}{value}")
        else:
            number = numbers.get(issue.entity_id, "")
            inv = script["invoices"].get(number)
            if not inv:
                continue
            if issue.code == "total_mismatch" or issue.field in ("subtotal", "vat", "total"):
                lines.append(f"{number}: subtotal {inv['subtotal']}, VAT {inv['vat']}, total {inv['total']}")
            elif issue.field == "issue_date":
                lines.append(f"{number}: issue date {inv['issue_date']}")
            else:
                lines.append(f"{number}: currency {inv['currency']}")
    lines = list(dict.fromkeys(lines))
    if behaviour == "partial_then_complete" and first:
        lines = lines[:1]
    return "reply", template.format("\n".join(lines))
