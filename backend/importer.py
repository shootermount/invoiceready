"""Read CSV/Excel uploads and load a dataset into the database."""
import io
import json

import pandas as pd

from . import config, db, service
from .ml.model import get_model
from .demo import CUSTOMER_FIELDS, INVOICE_FIELDS, generate_demo

ALIASES = {
    "id": "customer_id", "customer": "customer_id", "name": "name_en", "trade_name_en": "name_en",
    "customer_name": "name_en", "trade_name_ar": "name_ar", "country": "country_code",
    "invoice_no": "invoice_number", "number": "invoice_number", "date": "issue_date",
    "invoice_date": "issue_date", "net": "subtotal", "vat_amount": "vat", "tax": "vat",
    "total_amount": "total", "tax_registration_number": "trn",
}


class ImportProblem(ValueError):
    """The file cannot be used; the message is shown to the user."""


def _clean(df: pd.DataFrame, fields: list[str], required: list[str], label: str) -> list[dict]:
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    df = df.rename(columns={a: f for a, f in ALIASES.items() if a in df.columns and f not in df.columns})
    missing = [f for f in required if f not in df.columns]
    if missing:
        raise ImportProblem(f"{label}: missing columns {missing}. Found: {list(df.columns)}")
    if df.columns.duplicated().any():
        raise ImportProblem(f"{label}: duplicate column names")
    for f in fields:
        if f not in df.columns:
            df[f] = ""
    df = df[fields].fillna("").astype(str).apply(lambda s: s.str.strip())
    if "issue_date" in fields:  # Excel dates arrive as "2026-01-05 00:00:00"
        df["issue_date"] = df["issue_date"].str.replace(r"[ T]00:00:00$", "", regex=True)
    return [r for r in df.to_dict("records") if any(r.values())]


def _read_csv(content: bytes, label: str) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "cp1256"):
        try:
            return pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, encoding=encoding,
                               sep=None, engine="python")
        except UnicodeDecodeError:
            continue
        except Exception as e:
            raise ImportProblem(f"{label}: cannot read CSV ({e})") from e
    raise ImportProblem(f"{label}: unknown text encoding, please save as UTF-8")


def _read_excel(content: bytes, label: str) -> dict[str, pd.DataFrame]:
    try:
        sheets = pd.read_excel(io.BytesIO(content), sheet_name=None, dtype=str, keep_default_na=False)
    except Exception as e:
        raise ImportProblem(f"{label}: cannot read Excel file ({e})") from e
    return {name.strip().lower(): df for name, df in sheets.items()}


def parse_upload(customers: tuple[str, bytes], invoices: tuple[str, bytes] | None):
    """Accepts two CSV/XLSX files, or one workbook with 'customers' and 'invoices' sheets."""
    def load(file, wanted):
        name, content = file
        if len(content) > config.MAX_UPLOAD_BYTES:
            raise ImportProblem(f"{name}: file is larger than 10 MB")
        if name.lower().endswith((".xlsx", ".xlsm")):
            sheets = _read_excel(content, name)
            return sheets.get(wanted, next(iter(sheets.values()))), sheets
        if name.lower().endswith(".csv"):
            return _read_csv(content, name), {}
        raise ImportProblem(f"{name}: only .csv and .xlsx files are supported")

    customer_df, sheets = load(customers, "customers")
    if invoices:
        invoice_df = load(invoices, "invoices")[0]
    else:
        invoice_df = sheets.get("invoices")
    customer_rows = _clean(customer_df, CUSTOMER_FIELDS, ["customer_id", "name_en"], "Customers")
    invoice_rows = [] if invoice_df is None else _clean(
        invoice_df, INVOICE_FIELDS, ["invoice_number", "customer_id"], "Invoices")
    if not customer_rows:
        raise ImportProblem("Customers: the file has no rows")
    if len(customer_rows) > config.MAX_CUSTOMERS or len(invoice_rows) > config.MAX_INVOICES:
        raise ImportProblem(f"Too many rows (limit: {config.MAX_CUSTOMERS} customers, "
                            f"{config.MAX_INVOICES} invoices)")
    return customer_rows, invoice_rows


def load_dataset(customers: list[dict], invoices: list[dict], source: str) -> dict:
    """Replace all data. Rows that cannot be linked are reported, never dropped silently."""
    get_model()  # may train on first use: do it before taking the write lock
    skipped, seen, numbers = [], set(), set()
    scripts = generate_demo()["inbox"]
    with db.tx() as con:
        db.clear(con)
        for c in customers:
            cid = c["customer_id"]
            if not cid or cid in seen:
                skipped.append(f"customer '{c['name_en']}': " + ("customer_id is repeated: " + cid if cid
                                                                  else "customer_id is empty"))
                continue
            seen.add(cid)
            con.execute(f"INSERT INTO customers ({','.join(CUSTOMER_FIELDS)}) "
                        f"VALUES ({','.join('?' * len(CUSTOMER_FIELDS))})", [c[f] for f in CUSTOMER_FIELDS])
            # Simulated replies exist only for the bundled sample customers.
            script = scripts.get(cid)
            if script and script["name_en"] == c["name_en"]:
                con.execute("INSERT INTO simulated_inbox VALUES (?,?)", (cid, json.dumps(script)))
        for i in invoices:
            number = i["invoice_number"]
            if i["customer_id"] not in seen:
                skipped.append(f"invoice '{number}': unknown customer_id '{i['customer_id']}'")
            elif number and number in numbers:
                skipped.append(f"invoice '{number}': invoice_number is repeated")
            else:
                numbers.add(number)
                con.execute(f"INSERT INTO invoices ({','.join(INVOICE_FIELDS)}) "
                            f"VALUES ({','.join('?' * len(INVOICE_FIELDS))})", [i[f] for f in INVOICE_FIELDS])
        n_inv = db.one(con, "SELECT COUNT(*) n FROM invoices")["n"]
        db.log(con, "user", "data_loaded", f"{source}: {len(seen)} customers, {n_inv} invoices, "
                                           f"{len(skipped)} rows skipped")
        for s in skipped[:200]:
            db.log(con, "system", "row_skipped", s)
        for cid in sorted(seen):
            service.sync_issues(con, cid)
        for key, value in (("source", source), ("before", json.dumps(service.readiness(con)))):
            con.execute("INSERT INTO meta VALUES (?,?)", (key, value))
        service.detect_duplicates(con)
    return {"customers": len(seen), "invoices": n_inv, "skipped": skipped[:200], "skipped_count": len(skipped)}
