"""CSV and Excel export."""
import io
import re

import pandas as pd

from . import db

QUERIES = {
    "customers": """SELECT c.customer_id, name_en, name_ar, trn, tin, country_code, emirate, city, address, email,
        CASE WHEN EXISTS (SELECT 1 FROM issues s WHERE s.customer_id=c.customer_id AND s.status='open')
        THEN 'no' ELSE 'yes' END AS ready FROM customers c WHERE merged_into IS NULL ORDER BY c.customer_id""",
    "invoices": """SELECT invoice_number, customer_id, issue_date, currency, subtotal, vat, total,
        CASE WHEN EXISTS (SELECT 1 FROM issues s WHERE s.customer_id=i.customer_id AND s.status='open'
        AND (s.entity_type='customer' OR s.entity_id=CAST(i.id AS TEXT)))
        THEN 'no' ELSE 'yes' END AS ready FROM invoices i ORDER BY i.id""",
    "changes": """SELECT h.customer_id, h.entity_type, COALESCE(i.invoice_number, h.entity_id) AS record, h.field,
        old_value AS before, new_value AS after, source, decided_at FROM changes h
        LEFT JOIN invoices i ON h.entity_type='invoice' AND h.entity_id=CAST(i.id AS TEXT)
        WHERE h.status='applied' ORDER BY h.id""",
    "open_issues": """SELECT s.customer_id, s.entity_type, COALESCE(i.invoice_number, s.entity_id) AS record,
        s.field, s.message, s.value FROM issues s
        LEFT JOIN invoices i ON s.entity_type='invoice' AND s.entity_id=CAST(i.id AS TEXT)
        WHERE s.status='open' ORDER BY s.id""",
    "merged": "SELECT customer_id, name_en, merged_into FROM customers WHERE merged_into IS NOT NULL",
    "journal": "SELECT ts, actor, action, customer_id, details FROM journal ORDER BY id",
}


def _safe(value):
    """Stop spreadsheets from running cell text as a formula; plain numbers are left alone."""
    if isinstance(value, str) and re.match(r"[=+\-@\t\r]", value) and not re.fullmatch(r"-?[\d.,]+", value):
        return "'" + value
    return value


def _frame(name: str) -> pd.DataFrame:
    with db.read() as con:
        cursor = con.execute(QUERIES[name])
        columns = [d[0] for d in cursor.description]
        return pd.DataFrame([[_safe(v) for v in r] for r in cursor], columns=columns)


def to_csv(name: str) -> bytes:
    return _frame(name).to_csv(index=False).encode("utf-8-sig")


def to_xlsx() -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name in QUERIES:
            _frame(name).to_excel(writer, sheet_name=name, index=False)
    return buffer.getvalue()
