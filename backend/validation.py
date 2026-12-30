"""Deterministic checks. No ML and no LLM: plain code plus rules.yaml."""
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache

import yaml

from .config import RULES_PATH


@dataclass(frozen=True)
class Issue:
    entity_type: str  # customer | invoice
    entity_id: str
    field: str
    code: str
    message: str
    value: str = ""


@lru_cache
def rules() -> dict:
    return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))


def label(field: str) -> str:
    return field.upper() if field in ("trn", "tin", "vat") else field.replace("_", " ").capitalize()


def parse_amount(value: str) -> Decimal | None:
    """Strict money parser: '1234.50' or '1,234.50'. Returns None for anything else."""
    text = (value or "").strip()
    if re.fullmatch(r"-?[0-9]{1,3}(,[0-9]{3})+(\.[0-9]{1,2})?", text):
        text = text.replace(",", "")
    return Decimal(text) if re.fullmatch(r"-?[0-9]{1,15}(\.[0-9]{1,2})?", text) else None


def valid_trn(value: str) -> bool:
    return re.fullmatch(rf"[0-9]{{{rules()['trn_length']}}}", value or "") is not None


def valid_tin(value: str) -> bool:
    return re.fullmatch(rf"[0-9]{{{rules()['tin_length']}}}", value or "") is not None


def _missing(entity_type: str, entity_id: str, row: dict, fields: list[str]) -> list[Issue]:
    return [Issue(entity_type, entity_id, f, "required_missing", f"{label(f)} is missing")
            for f in fields if not (row.get(f) or "").strip()]


def validate_customer(c: dict) -> list[Issue]:
    r, cid = rules(), str(c["customer_id"])
    c = {k: v.strip() if isinstance(v, str) else v for k, v in c.items()}
    issues = _missing("customer", cid, c, r["customer"]["required"])

    def add(field, code, message):
        issues.append(Issue("customer", cid, field, code, message, c[field]))

    trn, tin, country = (c.get(k) or "" for k in ("trn", "tin", "country_code"))
    if trn and not valid_trn(trn):
        add("trn", "trn_format", f"TRN must be exactly {r['trn_length']} digits")
    if tin and not valid_tin(tin):
        add("tin", "tin_format", f"TIN must be exactly {r['tin_length']} digits")
    if valid_trn(trn) and valid_tin(tin) and not trn.startswith(tin):
        add("tin", "tin_trn_mismatch", f"TIN does not match the first {r['tin_length']} digits of the TRN")
    if country and country != r["country_code"]:
        add("country_code", "country_code", f"Country code must be {r['country_code']}")
    return issues


def validate_invoice(inv: dict) -> list[Issue]:
    r, iid = rules()["invoice"], str(inv["id"])
    inv = {k: v.strip() if isinstance(v, str) else v for k, v in inv.items()}
    issues = _missing("invoice", iid, inv, r["required"])

    def add(field, code, message):
        issues.append(Issue("invoice", iid, field, code, message, inv[field]))

    amounts = {}
    for field in r["amounts"]:
        amounts[field] = parse_amount(inv.get(field) or "")
        if inv.get(field) and amounts[field] is None:
            add(field, "amount_format", f"{label(field)} is not a valid amount")
    if inv.get("issue_date"):
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", inv["issue_date"]):
                raise ValueError
            date.fromisoformat(inv["issue_date"])
        except ValueError:
            add("issue_date", "date_format", "Issue date must be a valid YYYY-MM-DD date")
    subtotal, vat, total = (amounts.get(k) for k in ("subtotal", "vat", "total"))
    if None not in (subtotal, vat, total) and subtotal + vat != total:
        add("total", "total_mismatch", f"Subtotal + VAT = {subtotal + vat}, but total = {total}")
    return issues
