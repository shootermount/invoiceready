import pytest

from backend.parser import needs_person, parse_reply

C = "customer"


@pytest.mark.parametrize("text, expected", [
    ("TRN: 999 1234 5670 0003\nTIN: 9991234567", {(C, "trn"): "999123456700003", (C, "tin"): "9991234567"}),
    ("Our tax registration number is 999123456700003.", {(C, "trn"): "999123456700003"}),
    ("رقم التسجيل الضريبي: ٩٩٩١٢٣٤٥٦٧٠٠٠٠٣", {(C, "trn"): "999123456700003"}),
    ("Address is Office 5, Demo Street.\nCity: Dubai",
     {(C, "address"): "Office 5, Demo Street", (C, "city"): "Dubai"}),
    ("Country: United Arab Emirates\nEmirate: abu dhabi", {(C, "country_code"): "AE", (C, "emirate"): "Abu Dhabi"}),
    ("> TRN: 111111111111111\nWe will check and come back.", {}),
])
def test_customer_fields(text, expected):
    assert parse_reply(text) == expected


def test_invoice_lines_do_not_mix():
    text = ("INV-10: subtotal 1,000.00, VAT 5%: 50.00, total 1,050.00\n"
            "INV-101: issue date 2026-03-04\nINV-7: currency is aed")
    assert parse_reply(text, {"1": "INV-10", "2": "INV-101", "3": "INV-7"}) == {
        ("1", "subtotal"): "1000.00", ("1", "vat"): "50.00", ("1", "total"): "1050.00",
        ("2", "issue_date"): "2026-03-04", ("3", "currency"): "AED"}


def test_needs_person():
    assert needs_person("We are not registered for VAT")
    assert not needs_person("TRN: 999123456700003")
