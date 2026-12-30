"""The agent: a state machine that picks the next step for each customer.

It may draft, "send" (simulated), read replies and PROPOSE changes. It has no code path that
edits customer or invoice data: only approve() and manual_fix(), called by a person, do that.
"""
from . import db, inbox, llm
from .parser import needs_person, parse_reply
from .service import Conflict, get_customer, get_invoices, sync_issues, validate_all
from .templates import INTRO, KEEP, build_message
from .validation import Issue, parse_amount, valid_trn

MAX_ATTEMPTS = 2  # first request plus one follow-up or reminder
TRANSITIONS = {
    "found": {"message_drafted", "needs_human", "fixed"},
    "message_drafted": {"waiting_reply", "needs_human", "fixed"},
    "waiting_reply": {"reply_received", "message_drafted", "needs_human", "fixed"},
    "reply_received": {"awaiting_approval", "message_drafted", "needs_human", "fixed"},
    "awaiting_approval": {"fixed", "message_drafted", "needs_human"},
    "needs_human": {"fixed"},
    "fixed": {"found"},
}
AMOUNTS = ("subtotal", "vat", "total")
CUSTOMER_EDITABLE = ("name_en", "name_ar", "trn", "tin", "country_code", "emirate", "city", "address")
INVOICE_EDITABLE = ("invoice_number", "issue_date", "currency", *AMOUNTS)
NOT_ASKABLE = {"invoice_number"}  # our own document number: a customer cannot supply it


def get_case(con, cid: str) -> dict:
    case = db.one(con, "SELECT * FROM cases WHERE customer_id=?", cid)
    if not case:
        raise Conflict("This customer has no open case")
    return case


def set_status(con, cid: str, new: str, reason: str, actor: str = "agent") -> None:
    old = get_case(con, cid)["status"]
    if new not in TRANSITIONS[old]:
        raise Conflict(f"Transition {old} -> {new} is not allowed")
    con.execute("UPDATE cases SET status=?, note=?, updated_at=? WHERE customer_id=?", (new, reason, db.now(), cid))
    db.log(con, actor, f"{old} -> {new}", reason, cid)


def pending(con, cid: str) -> list[dict]:
    return db.rows(con, "SELECT * FROM changes WHERE customer_id=? AND status='pending' ORDER BY id", cid)


def _with_changes(con, cid: str, changes: list[dict]) -> tuple[dict, list[dict]]:
    """Copies of the records with changes applied in memory only."""
    customer, invoices = get_customer(con, cid), get_invoices(con, cid)
    by_id = {str(i["id"]): i for i in invoices}
    for c in changes:
        target = customer if c["entity_type"] == "customer" else by_id.get(c["entity_id"])
        if target is not None:
            target[c["field"]] = c["new_value"]
    return customer, invoices


def remaining_issues(con, cid: str) -> list[Issue]:
    """What would still be wrong if every pending proposal were approved."""
    return validate_all(*_with_changes(con, cid, pending(con, cid)))


def _numbers(con, cid: str) -> dict[str, str]:
    return {str(i["id"]): i["invoice_number"] for i in get_invoices(con, cid)}


# ---------- one agent step ----------

def step(con, cid: str) -> dict:
    """Decide and perform the next step. Returns {status, moved, reason}."""
    case = get_case(con, cid)
    handler = {"found": _on_found, "message_drafted": _on_drafted, "waiting_reply": _on_waiting,
               "reply_received": _on_reply}.get(case["status"])
    if handler:
        handler(con, cid, case)
    after = get_case(con, cid)
    moved = after["status"] != case["status"]
    reason = after["note"] if moved else {
        "awaiting_approval": "Waiting for a person to approve or reject the proposal",
        "needs_human": "A person has to resolve this case",
        "waiting_reply": "No simulated inbox for this customer: paste the reply manually",
        "fixed": "Nothing to do"}.get(after["status"], "")
    return {"status": after["status"], "moved": moved, "reason": reason}


def run_until_blocked(con, cid: str) -> dict:
    result = step(con, cid)
    for _ in range(20):
        if not result["moved"]:
            break
        result = step(con, cid)
    return result


def _on_found(con, cid, case):
    issues = remaining_issues(con, cid)
    if not issues:
        return set_status(con, cid, "fixed", "All checks pass")
    blocked = sorted({i.field for i in issues if i.field in NOT_ASKABLE})
    if blocked:
        return set_status(con, cid, "needs_human", f"Customer cannot provide: {', '.join(blocked)}")
    _draft(con, cid, "request", issues, f"{len(issues)} problem(s) need data from the customer")


def _draft(con, cid, kind, issues, reason, remarks=()):
    intro = llm.polish_intro(INTRO[kind][0], KEEP[kind])
    en, ar = build_message(kind, get_customer(con, cid), issues, _numbers(con, cid), remarks, intro)
    con.execute("INSERT INTO messages (customer_id, direction, kind, body_en, body_ar, status, source, created_at) "
                "VALUES (?,'out',?,?,?,'draft',?,?)", (cid, kind, en, ar, "llm" if intro else "template", db.now()))
    set_status(con, cid, "message_drafted", reason)


def _on_drafted(con, cid, case):
    con.execute("UPDATE messages SET status='sent (simulated)' WHERE customer_id=? AND status='draft'", (cid,))
    con.execute("UPDATE cases SET attempts=attempts+1 WHERE customer_id=?", (cid,))
    set_status(con, cid, "waiting_reply", f"Request {case['attempts'] + 1} of {MAX_ATTEMPTS} sent (simulated)")


def _on_waiting(con, cid, case):
    issues = remaining_issues(con, cid)
    state, text = inbox.fetch_reply(con, cid, issues, case["attempts"], _numbers(con, cid))
    if state == "reply":
        add_reply(con, cid, text, "simulated")
    elif state == "silent" and case["attempts"] < MAX_ATTEMPTS:
        _draft(con, cid, "reminder", issues, "No reply: sending a reminder")
    elif state == "silent":
        set_status(con, cid, "needs_human", f"No reply after {case['attempts']} messages")


def add_reply(con, cid: str, text: str, source: str) -> None:
    text = text.strip()
    if not text:
        raise Conflict("The reply is empty")
    if get_case(con, cid)["status"] != "waiting_reply":
        raise Conflict("A reply can be added only while the case is waiting for one")
    con.execute("INSERT INTO messages (customer_id, direction, kind, body_en, body_ar, status, source, created_at) "
                "VALUES (?,'in','reply',?,'','received',?,?)", (cid, text[:10_000], source, db.now()))
    set_status(con, cid, "reply_received", f"Reply received ({source})", "agent" if source == "simulated" else "user")


def _on_reply(con, cid, case):
    reply = db.one(con, "SELECT body_en FROM messages WHERE customer_id=? AND direction='in' ORDER BY id DESC", cid)
    why = needs_person(reply["body_en"])
    if why:
        return set_status(con, cid, "needs_human", why.capitalize())
    remarks = _propose(con, cid, reply["body_en"])
    left = remaining_issues(con, cid)
    count = len(pending(con, cid))
    if not left and count:
        set_status(con, cid, "awaiting_approval", f"{count} change(s) proposed; all checks would pass")
    elif case["attempts"] < MAX_ATTEMPTS:
        _draft(con, cid, "follow_up", left, f"Reply is incomplete: {len(left)} problem(s) left", remarks)
    else:
        set_status(con, cid, "needs_human",
                   f"Still {len(left)} problem(s) after {case['attempts']} messages"
                   + (f"; {count} valid change(s) can be approved" if count else ""))


def _askable(issues: list[Issue]) -> dict[tuple[str, str, str], None]:
    """Fields the agent may change: only those tied to an open problem."""
    allowed = {}
    for i in issues:
        fields = AMOUNTS if i.field in AMOUNTS else ("trn", "tin") if i.field in ("trn", "tin") else (i.field,)
        allowed.update({(i.entity_type, i.entity_id, f): None for f in fields if f not in NOT_ASKABLE})
    return allowed


def _propose(con, cid: str, text: str) -> list[str]:
    """Turn a reply into pending changes that pass validation. Returns remarks about bad values."""
    customer, invoices = get_customer(con, cid), get_invoices(con, cid)
    issues = remaining_issues(con, cid)
    allowed = _askable(issues)
    asked_invoices = {i.entity_id for i in issues if i.entity_type == "invoice"}
    parsed = parse_reply(text, {k: v for k, v in _numbers(con, cid).items() if k in asked_invoices})
    values, ignored = {}, []
    for (scope, field), value in parsed.items():
        key = ("customer", cid, field) if scope == "customer" else ("invoice", scope, field)
        if key in allowed:
            values[key] = (value, "reply")
        else:
            ignored.append(field)
    missed = [f for (t, _, f) in allowed if t == "customer" and ("customer", cid, f) not in values]
    if missed and not parsed:  # the model is only a fallback for replies the parser cannot read
        for field, value in llm.extract_fields(text, missed).items():
            values[("customer", cid, field)] = (value, "llm")
    if ignored:
        db.log(con, "agent", "reply_values_ignored", f"Not requested: {', '.join(sorted(set(ignored)))}", cid)

    # Values that follow from others by definition.
    trn_new = values.get(("customer", cid, "trn"), (None,))[0]
    trn = trn_new if valid_trn(trn_new or "") else customer["trn"]
    tin_key = ("customer", cid, "tin")
    if tin_key not in values and valid_trn(trn) and any(i.field == "tin" for i in issues):
        values[tin_key] = (trn[:10], "derived from TRN")
    for inv in invoices:
        iid = str(inv["id"])
        get = lambda f: values.get(("invoice", iid, f), (inv[f],))[0]  # noqa: E731
        given = [f for f in AMOUNTS if ("invoice", iid, f) in values]
        if {"subtotal", "vat"} <= set(given) and "total" not in given:
            a, b = parse_amount(get("subtotal")), parse_amount(get("vat"))
            if a is not None and b is not None:
                values[("invoice", iid, "total")] = (str(a + b), "calculated")

    # Test the values on a copy and keep only the ones that leave no problem behind.
    old = {("customer", cid, f): customer[f] for f in CUSTOMER_EDITABLE}
    old |= {("invoice", str(i["id"]), f): i[f] for i in invoices for f in INVOICE_EDITABLE}
    trial = [{"entity_type": t, "entity_id": e, "field": f, "new_value": v} for (t, e, f), (v, _) in values.items()]
    after = validate_all(*_with_changes(con, cid, pending(con, cid) + trial))
    bad = {}
    for i in after:
        group = AMOUNTS if i.code == "total_mismatch" else ("trn", "tin") if i.code == "tin_trn_mismatch" else (i.field,)
        bad.update({(i.entity_type, i.entity_id, f): i for f in group})
    remarks = []
    for key, (value, source) in values.items():
        if key in bad:
            remark = f"the value \"{value}\" was not accepted ({bad[key].message})"
            remarks.append(remark)
            db.log(con, "agent", "value_rejected", f"{key[2]}: {remark}", cid)
        elif value != old[key]:
            con.execute("UPDATE changes SET status='superseded' WHERE customer_id=? AND status='pending' "
                        "AND entity_type=? AND entity_id=? AND field=?", (cid, *key))
            con.execute("INSERT INTO changes (customer_id, entity_type, entity_id, field, old_value, new_value, "
                        "source, status, created_at) VALUES (?,?,?,?,?,?,?,'pending',?)",
                        (cid, *key, old[key], value, source, db.now()))
            db.log(con, "agent", "change_proposed", f"{key[2]}: '{old[key]}' -> '{value}' ({source})", cid)
    return remarks


# ---------- decisions made by a person ----------

def _write(con, cid: str, entity_type: str, entity_id: str, field: str, value: str, expected: str) -> None:
    """The only place where customer or invoice data is changed."""
    if entity_type == "customer" and field in CUSTOMER_EDITABLE and entity_id == cid:
        sql, key = f"UPDATE customers SET {field}=? WHERE customer_id=? AND {field}=?", cid
    elif entity_type == "invoice" and field in INVOICE_EDITABLE:
        sql, key = f"UPDATE invoices SET {field}=? WHERE id=? AND {field}=? AND customer_id=?", entity_id
    else:
        raise Conflict(f"Field {field} cannot be edited")
    args = (value, key, expected) + ((cid,) if entity_type == "invoice" else ())
    if con.execute(sql, args).rowcount != 1:
        raise Conflict(f"{field} has changed since the proposal was made. Please review again")


def _finish(con, cid: str, status: str) -> None:
    """Re-check after a change and choose the next state."""
    left = sync_issues(con, cid)
    if not left:
        set_status(con, cid, "fixed", "Re-checked: all checks pass", "user")
    elif status == "awaiting_approval":
        if get_case(con, cid)["attempts"] < MAX_ATTEMPTS:
            _draft(con, cid, "follow_up", left, f"{len(left)} problem(s) left after approval")
        else:
            set_status(con, cid, "needs_human", f"{len(left)} problem(s) left after approval")
    else:
        db.log(con, "agent", "rechecked", f"{len(left)} problem(s) left", cid)


def approve(con, cid: str, change_ids: list[int]) -> None:
    status = get_case(con, cid)["status"]
    changes = pending(con, cid)
    if status not in ("awaiting_approval", "needs_human") or not changes:
        raise Conflict("There is nothing to approve")
    if sorted(change_ids) != [c["id"] for c in changes]:
        raise Conflict("The proposal has changed. Please review it again")
    for c in changes:
        _write(con, cid, c["entity_type"], c["entity_id"], c["field"], c["new_value"], c["old_value"])
        con.execute("UPDATE changes SET status='applied', decided_at=? WHERE id=?", (db.now(), c["id"]))
        db.log(con, "user", "change_approved", f"{c['field']}: '{c['old_value']}' -> '{c['new_value']}'", cid)
    _finish(con, cid, status)


def reject(con, cid: str, note: str = "") -> None:
    if not pending(con, cid) or get_case(con, cid)["status"] not in ("awaiting_approval", "needs_human"):
        raise Conflict("There is nothing to reject")
    con.execute("UPDATE changes SET status='rejected', decided_at=? WHERE customer_id=? AND status='pending'",
                (db.now(), cid))
    db.log(con, "user", "change_rejected", note or "No comment", cid)
    if get_case(con, cid)["status"] == "awaiting_approval":
        set_status(con, cid, "needs_human", "Proposal rejected" + (f": {note}" if note else ""), "user")


def manual_fix(con, cid: str, edits: list[dict]) -> None:
    """A person types the right values. Typing and saving is the approval."""
    status = get_case(con, cid)["status"]
    if status == "fixed":
        raise Conflict("This case is already fixed")
    customer = get_customer(con, cid)
    invoices = {str(i["id"]): i for i in get_invoices(con, cid)}
    done = 0
    for e in edits:
        record = customer if e["entity_type"] == "customer" else invoices.get(e["entity_id"])
        value = e["value"].strip()
        if record is None or e["field"] not in CUSTOMER_EDITABLE + INVOICE_EDITABLE:
            raise Conflict(f"Field {e['field']} cannot be edited")
        if value == record.get(e["field"]):
            continue
        _write(con, cid, e["entity_type"], e["entity_id"], e["field"], value, record[e["field"]])
        con.execute("UPDATE changes SET status='superseded' WHERE customer_id=? AND status='pending' "
                    "AND entity_type=? AND entity_id=? AND field=?", (cid, e["entity_type"], e["entity_id"], e["field"]))
        con.execute("INSERT INTO changes (customer_id, entity_type, entity_id, field, old_value, new_value, source, "
                    "status, created_at, decided_at) VALUES (?,?,?,?,?,?,'manual','applied',?,?)",
                    (cid, e["entity_type"], e["entity_id"], e["field"], record[e["field"]], value, db.now(), db.now()))
        db.log(con, "user", "manual_fix", f"{e['field']}: '{record[e['field']]}' -> '{value}'", cid)
        done += 1
    if not done:
        raise Conflict("No values were changed")
    if not sync_issues(con, cid):
        con.execute("UPDATE changes SET status='superseded' WHERE customer_id=? AND status='pending'", (cid,))
        set_status(con, cid, "fixed", "Fixed manually; all checks pass", "user")
    else:
        db.log(con, "agent", "rechecked", "Problems are still open after the manual fix", cid)
