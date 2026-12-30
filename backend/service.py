"""Shared operations: issues, readiness, duplicates."""
from . import db
from .ml.candidates import nearest_names
from .ml.features import baseline_score
from .ml.model import get_model, score_pairs
from .names import normalize
from .validation import Issue, validate_customer, validate_invoice


class Conflict(ValueError):
    """The action is not possible in the current state."""


class NotFound(ValueError):
    pass


def get_customer(con, cid: str) -> dict:
    customer = db.one(con, "SELECT * FROM customers WHERE customer_id=?", cid)
    if not customer:
        raise NotFound(f"Customer {cid} not found")
    return customer


def get_invoices(con, cid: str) -> list[dict]:
    return db.rows(con, "SELECT * FROM invoices WHERE customer_id=? ORDER BY id", cid)


def validate_all(customer: dict, invoices: list[dict]) -> list[Issue]:
    return validate_customer(customer) + [x for inv in invoices for x in validate_invoice(inv)]


def sync_issues(con, cid: str) -> list[Issue]:
    """Re-validate a customer, update the issue list and open a case if needed."""
    customer = get_customer(con, cid)
    current = [] if customer["merged_into"] else validate_all(customer, get_invoices(con, cid))
    fresh = {(i.entity_type, i.entity_id, i.field, i.code): i for i in current}
    for row in db.rows(con, "SELECT * FROM issues WHERE customer_id=? AND status='open'", cid):
        key = (row["entity_type"], row["entity_id"], row["field"], row["code"])
        if key in fresh:
            issue = fresh.pop(key)
            con.execute("UPDATE issues SET message=?, value=? WHERE id=?", (issue.message, issue.value, row["id"]))
        else:
            con.execute("UPDATE issues SET status='resolved', resolved_at=? WHERE id=?", (db.now(), row["id"]))
    for i in fresh.values():
        con.execute("INSERT INTO issues (customer_id, entity_type, entity_id, field, code, message, value, created_at)"
                    " VALUES (?,?,?,?,?,?,?,?)",
                    (cid, i.entity_type, i.entity_id, i.field, i.code, i.message, i.value, db.now()))
    if current:
        case = db.one(con, "SELECT status FROM cases WHERE customer_id=?", cid)
        if not case or case["status"] == "fixed":
            con.execute("INSERT OR REPLACE INTO cases (customer_id, status, attempts, note, updated_at) "
                        "VALUES (?, 'found', 0, '', ?)", (cid, db.now()))
            db.log(con, "agent", "issues_found", "; ".join(i.message for i in current), cid)
    return current


def readiness(con) -> dict:
    """A customer is ready when neither its record nor its invoices have open issues."""
    r = db.one(con, """
        SELECT (SELECT COUNT(*) FROM customers WHERE merged_into IS NULL) customers,
               (SELECT COUNT(DISTINCT customer_id) FROM issues WHERE status='open') not_ready,
               (SELECT COUNT(*) FROM invoices) invoices,
               (SELECT COUNT(*) FROM invoices i WHERE EXISTS (SELECT 1 FROM issues s WHERE s.status='open'
                  AND s.customer_id=i.customer_id AND (s.entity_type='customer'
                  OR s.entity_id=CAST(i.id AS TEXT)))) invoices_not_ready""")
    ready, inv_ready = r["customers"] - r["not_ready"], r["invoices"] - r["invoices_not_ready"]
    return {"customers": r["customers"], "ready": ready, "invoices": r["invoices"], "invoices_ready": inv_ready,
            "percent": round(100 * ready / r["customers"], 1) if r["customers"] else 0.0,
            "invoices_percent": round(100 * inv_ready / r["invoices"], 1) if r["invoices"] else 0.0}


# ---------- duplicates: the model suggests, a person decides ----------

def detect_duplicates(con) -> None:
    customers = db.rows(con, "SELECT * FROM customers WHERE merged_into IS NULL AND name_en<>'' ORDER BY customer_id")
    if len(customers) < 2:
        return
    near = nearest_names([normalize(c["name_en"]) or "?" for c in customers], 8)
    pairs = sorted({(min(i, int(j)), max(i, int(j))) for i, row in enumerate(near) for j in row if i != j})
    candidates = [(customers[i], customers[j]) for i, j in pairs]
    threshold = get_model()["threshold"]
    found = 0
    for (a, b), p in zip(candidates, score_pairs(candidates)):
        if p < threshold:
            continue
        found += 1
        con.execute("INSERT INTO duplicates (a_id, b_id, probability, rapidfuzz, suggested_survivor) VALUES (?,?,?,?,?)",
                    (a["customer_id"], b["customer_id"], round(float(p), 4),
                     round(baseline_score(a["name_en"], b["name_en"]), 4), _better_record(con, a, b)))
    db.log(con, "agent", "duplicates_suggested", f"{found} possible duplicate pairs, waiting for a person")


def _better_record(con, a: dict, b: dict) -> str:
    def quality(c):
        return -len(validate_customer(c)), len(get_invoices(con, c["customer_id"]))
    return b["customer_id"] if quality(b) > quality(a) else a["customer_id"]


def _pending_duplicate(con, dup_id: int) -> dict:
    d = db.one(con, "SELECT * FROM duplicates WHERE id=?", dup_id)
    if not d:
        raise NotFound(f"Duplicate suggestion {dup_id} not found")
    if d["status"] != "pending":
        raise Conflict(f"This suggestion is already {d['status']}")
    return d


def merge_duplicate(con, dup_id: int, survivor: str) -> None:
    d = _pending_duplicate(con, dup_id)
    if survivor not in (d["a_id"], d["b_id"]):
        raise Conflict("Survivor must be one of the two records")
    loser = d["b_id"] if survivor == d["a_id"] else d["a_id"]
    moved = con.execute("UPDATE invoices SET customer_id=? WHERE customer_id=?", (survivor, loser)).rowcount
    con.execute("UPDATE customers SET merged_into=? WHERE customer_id=?", (survivor, loser))
    con.execute("UPDATE duplicates SET status='merged', survivor=?, decided_at=? WHERE id=?",
                (survivor, db.now(), dup_id))
    con.execute("UPDATE duplicates SET status='obsolete', decided_at=? WHERE status='pending' AND ? IN (a_id, b_id)",
                (db.now(), loser))
    con.execute("UPDATE changes SET status='superseded', decided_at=? WHERE customer_id=? AND status='pending'",
                (db.now(), loser))
    con.execute("UPDATE cases SET status='fixed', note=?, updated_at=? WHERE customer_id=?",
                (f"Merged into {survivor}", db.now(), loser))
    db.log(con, "user", "duplicate_merged", f"{loser} merged into {survivor}, {moved} invoices moved", loser)
    sync_issues(con, loser)
    sync_issues(con, survivor)


def reject_duplicate(con, dup_id: int) -> None:
    d = _pending_duplicate(con, dup_id)
    con.execute("UPDATE duplicates SET status='rejected', decided_at=? WHERE id=?", (db.now(), dup_id))
    db.log(con, "user", "duplicate_rejected", f"{d['a_id']} and {d['b_id']} are different companies")
