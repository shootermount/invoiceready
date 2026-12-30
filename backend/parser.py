"""Extract field values from a customer's free-text reply (English or Arabic labels)."""
import re

EMIRATES = {"abu dhabi": "Abu Dhabi", "dubai": "Dubai", "sharjah": "Sharjah", "ajman": "Ajman",
            "umm al quwain": "Umm Al Quwain", "ras al khaimah": "Ras Al Khaimah", "fujairah": "Fujairah"}
UAE = {"ae", "are", "uae", "u.a.e", "u.a.e.", "united arab emirates", "الإمارات", "الامارات"}
SEP = r"\s*(?:\bis\b|:|=|-|–)\s*"
NUMBER_LABELS = {
    "trn": r"(?:\bTRN\b|tax registration (?:number|no\.?)|رقم التسجيل الضريبي)",
    "tin": r"(?:\bTIN\b|tax identification (?:number|no\.?)|رقم التعريف الضريبي)",
}
TEXT_LABELS = {
    "address": r"(?:\baddress\b|العنوان)", "city": r"(?:\bcity\b|المدينة)",
    "emirate": r"(?:\bemirate\b|الإمارة)", "country_code": r"(?:\bcountry(?: code)?\b|رمز الدولة)",
    "name_en": r"(?:\bcompany name\b|\btrade name\b)",
}
AMOUNT = r"[^\d\n]{0,15}([\d,]+(?:\.\d+)?)"
INVOICE_PATTERNS = {
    "subtotal": r"\bsub-?total\b" + AMOUNT,
    "vat": r"\bVAT\b(?:\s*\(?\d+(?:\.\d+)?\s*%\)?)?" + AMOUNT,
    "total": r"(?<![-\w])total\b" + AMOUNT,
    "issue_date": r"\bdate\b[^\d\n]{0,15}(\d{4}-\d{2}-\d{2})",
    "currency": r"\bcurrency\b(?:\s+is\b|\s*[:=])?\s*([A-Za-z]{3})\b",
}
NEEDS_PERSON = {
    r"not (?:\w+ )?registered (?:for|with) (?:VAT|the FTA|tax)|no VAT registration|غير مسجل":
        "customer says it is not registered for VAT",
    r"stop contacting|do not contact|legal department|lawyer": "customer asked for a person or refused",
    r"no longer (?:a customer|in business|operating)|company (?:is )?closed": "customer says it is inactive",
}


def clean_reply(text: str) -> str:
    """Western digits, no quoted lines from the original message."""
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(">"))


def needs_person(text: str) -> str | None:
    text = clean_reply(text)
    return next((why for pattern, why in NEEDS_PERSON.items() if re.search(pattern, text, re.I)), None)


def parse_reply(text: str, invoices: dict[str, str] | None = None) -> dict[tuple[str, str], str]:
    """Return {(scope, field): value}. Scope is 'customer' or an invoice id.

    `invoices` maps invoice id -> invoice number for the invoices we asked about.
    """
    text = clean_reply(text)
    found: dict[tuple[str, str], str] = {}

    numbers = {n: i for i, n in (invoices or {}).items() if n}
    if numbers:
        pattern = "|".join(re.escape(n) for n in sorted(numbers, key=len, reverse=True))
        hits = list(re.finditer(rf"(?<![\w-])({pattern})(?![\w-])", text, re.I))
        by_upper = {n.upper(): i for n, i in numbers.items()}
        blocks = []
        for k, hit in enumerate(hits):
            end = hits[k + 1].start() if k + 1 < len(hits) else len(text)
            block = re.split(r"\n\s*\n", text[hit.end():end])[0]
            blocks.append((hit.start(), hit.end() + len(block)))
            for field, regex in INVOICE_PATTERNS.items():
                m = re.search(regex, block, re.I)
                if m:
                    value = m[1].upper() if field == "currency" else m[1].strip(",").replace(",", "")
                    found[(by_upper[hit[1].upper()], field)] = value
        for start, end in reversed(blocks):  # invoice text must not leak into customer fields
            text = text[:start] + "\n" + text[end:]

    for field, label in NUMBER_LABELS.items():
        m = re.search(label + r"[^\d\n]{0,25}(\d[\d \-]*)", text, re.I)
        if m:
            found[("customer", field)] = re.sub(r"\D", "", m[1])
    for field, label in TEXT_LABELS.items():
        m = re.search(label + SEP + r"([^\n;]+)", text, re.I)
        if not m:
            continue
        value = m[1].strip().rstrip(".").strip()
        if field == "country_code":
            value = "AE" if value.lower() in UAE else value
        elif field == "emirate":
            value = next((v for k, v in EMIRATES.items() if k in value.lower()), "")
        if value:
            found[("customer", field)] = value[:300]
    return found
