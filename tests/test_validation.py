from decimal import Decimal

import pytest

from backend.validation import parse_amount, validate_customer, validate_invoice

GOOD = {"customer_id": "C1", "name_en": "Zarimon Trading LLC", "trn": "999123456700003", "tin": "9991234567",
        "country_code": "AE", "emirate": "Dubai", "city": "Dubai", "address": "Office 1"}
INV = {"id": 1, "invoice_number": "INV-1", "issue_date": "2026-01-31", "currency": "AED",
       "subtotal": "100.10", "vat": "0.20", "total": "100.30"}


def codes(issues):
    return {(i.field, i.code) for i in issues}


def test_valid_records():
    assert validate_customer(GOOD) == [] and validate_invoice(INV) == []


@pytest.mark.parametrize("change, expected", [
    ({"trn": "99912345670000"}, ("trn", "trn_format")),
    ({"trn": "9991234567O0003"}, ("trn", "trn_format")),
    ({"trn": "٩٩٩١٢٣٤٥٦٧٠٠٠٠٣"}, ("trn", "trn_format")),
    ({"trn": " "}, ("trn", "required_missing")),
    ({"tin": "999123456"}, ("tin", "tin_format")),
    ({"tin": "9991234568"}, ("tin", "tin_trn_mismatch")),
    ({"country_code": "UAE"}, ("country_code", "country_code")),
    ({"address": ""}, ("address", "required_missing")),
])
def test_customer_problems(change, expected):
    assert codes(validate_customer(GOOD | change)) == {expected}


@pytest.mark.parametrize("change, expected", [
    ({"total": "100.31"}, ("total", "total_mismatch")),
    ({"vat": "abc"}, ("vat", "amount_format")),
    ({"vat": "NaN"}, ("vat", "amount_format")),
    ({"subtotal": ""}, ("subtotal", "required_missing")),
    ({"issue_date": "2026-02-30"}, ("issue_date", "date_format")),
    ({"currency": ""}, ("currency", "required_missing")),
])
def test_invoice_problems(change, expected):
    assert codes(validate_invoice(INV | change)) == {expected}


def test_amounts_are_exact_decimals():
    assert validate_invoice(INV | {"subtotal": "0.10", "vat": "0.20", "total": "0.30"}) == []
    assert parse_amount("1,234.50") == Decimal("1234.50")
    assert parse_amount("1.234,50") is None and parse_amount("1e5") is None
