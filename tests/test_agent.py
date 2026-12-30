"""Agent behaviour on uploaded data, with replies typed by hand."""
import pytest

from backend import agent

HEAD = "customer_id,name_en,name_ar,trn,tin,country_code,emirate,city,address,email\n"
TRN = "999123456700003"


def load(client, *lines, invoices="invoice_number,customer_id,issue_date,currency,subtotal,vat,total\n"):
    r = client.post("/api/upload", files={
        "customers": ("c.csv", (HEAD + "\n".join(lines)).encode()), "invoices": ("i.csv", invoices.encode())})
    assert r.status_code == 200, r.text
    return r.json()


def row(cid="X1", trn=TRN, tin=TRN[:10], address="Office 1"):
    return f"{cid},Zarimon Trading LLC,,{trn},{tin},AE,Dubai,Dubai,{address},a@b.example"


def card(client, cid="X1"):
    return client.get(f"/api/customers/{cid}").json()


def reply(client, text, cid="X1"):
    return client.post(f"/api/customers/{cid}/reply", json={"text": text})


def approve(client, cid="X1"):
    ids = [c["id"] for c in card(client, cid)["changes"] if c["status"] == "pending"]
    return client.post(f"/api/customers/{cid}/approve", json={"change_ids": ids})


def test_happy_path_changes_only_after_approve(client):
    load(client, row(trn="", tin=""))
    states = [client.post("/api/customers/X1/step").json()["status"] for _ in range(3)]
    assert states == ["message_drafted", "waiting_reply", "waiting_reply"]  # no invented reply for real uploads
    message = card(client)["messages"][0]
    assert "TRN" in message["body_en"] and "رقم التسجيل" in message["body_ar"]

    assert reply(client, f"TRN: {TRN}").json()["status"] == "awaiting_approval"
    c = card(client)
    assert c["customer"]["trn"] == "" and c["customer"]["tin"] == ""
    assert {(x["field"], x["new_value"], x["source"]) for x in c["changes"]} == {
        ("trn", TRN, "reply"), ("tin", TRN[:10], "derived from TRN")}

    assert approve(client).json()["status"] == "fixed"
    c = card(client)
    assert c["customer"]["trn"] == TRN and all(i["status"] == "resolved" for i in c["issues"])
    path = [j["action"] for j in c["journal"] if "->" in j["action"]]
    assert path == ["found -> message_drafted", "message_drafted -> waiting_reply",
                    "waiting_reply -> reply_received", "reply_received -> awaiting_approval",
                    "awaiting_approval -> fixed"]


def test_bad_reply_gets_one_follow_up_then_a_person(client):
    load(client, row(trn=""))
    client.post("/api/customers/X1/run")
    assert reply(client, "TRN: 12345").json()["status"] == "waiting_reply"
    messages = card(client)["messages"]
    assert messages[-1]["kind"] == "follow_up" and '"12345" was not accepted' in messages[-1]["body_en"]
    assert reply(client, "TRN: 12345").json()["status"] == "needs_human"
    assert not [c for c in card(client)["changes"] if c["status"] == "pending"]


def test_trn_that_contradicts_tin_is_not_proposed(client):
    load(client, row(trn=""))
    client.post("/api/customers/X1/run")
    assert reply(client, "TRN: 999000000000003").json()["status"] == "waiting_reply"
    assert card(client)["changes"] == []


def test_reply_cannot_change_fields_that_were_not_asked(client):
    load(client, row(address=""))
    client.post("/api/customers/X1/run")
    reply(client, "Address: Office 9\nTRN: 999999999999999\nCity: Sharjah")
    c = card(client)
    assert [x["field"] for x in c["changes"]] == ["address"]
    assert any(j["action"] == "reply_values_ignored" for j in c["journal"])


def test_reject_and_manual_fix(client):
    load(client, row(address=""))
    client.post("/api/customers/X1/run")
    reply(client, "Address: Office 9")
    assert client.post("/api/customers/X1/reject", json={"note": "wrong"}).json()["status"] == "needs_human"
    assert card(client)["customer"]["address"] == ""
    edit = {"entity_type": "customer", "entity_id": "X1", "field": "address", "value": "Office 10"}
    assert client.post("/api/customers/X1/fix", json={"edits": [edit]}).json()["status"] == "fixed"
    assert card(client)["customer"]["address"] == "Office 10"


def test_manual_fix_cannot_touch_other_fields(client):
    load(client, row(address=""))
    for field in ("merged_into", "customer_id", "trn=''--"):
        edit = {"entity_type": "customer", "entity_id": "X1", "field": field, "value": "1"}
        assert client.post("/api/customers/X1/fix", json={"edits": [edit]}).status_code == 409


def test_stale_approval_is_refused(client):
    load(client, row(address=""))
    client.post("/api/customers/X1/run")
    reply(client, "Address: Office 9")
    assert client.post("/api/customers/X1/approve", json={"change_ids": [999]}).status_code == 409
    assert card(client)["customer"]["address"] == ""


def test_customer_not_registered_goes_to_a_person(client):
    load(client, row(trn=""))
    client.post("/api/customers/X1/run")
    assert reply(client, "Sorry, we are not registered for VAT.").json()["status"] == "needs_human"


def test_missing_invoice_number_is_not_asked(client):
    load(client, row(), invoices="invoice_number,customer_id,issue_date,currency,subtotal,vat,total\n"
                                 ",X1,2026-01-01,AED,10.00,0.50,10.50\n")
    assert client.post("/api/customers/X1/run").json()["status"] == "needs_human"


def test_invoice_total_fix(client):
    load(client, row(), invoices="invoice_number,customer_id,issue_date,currency,subtotal,vat,total\n"
                                 "A-1,X1,2026-01-01,AED,100.00,5.00,150.00\n")
    client.post("/api/customers/X1/run")
    assert reply(client, "A-1: subtotal 100.00, VAT 5.00").json()["status"] == "awaiting_approval"
    approve(client)
    assert card(client)["invoices"][0]["total"] == "105.00"


@pytest.mark.parametrize("old, new", [("found", "fixed"), ("awaiting_approval", "fixed"), ("fixed", "found")])
def test_allowed_transitions(old, new):
    assert new in agent.TRANSITIONS[old]


def test_agent_cannot_skip_approval():
    assert agent.TRANSITIONS["waiting_reply"].isdisjoint({"awaiting_approval"})
    assert agent.TRANSITIONS["needs_human"] == {"fixed"}
