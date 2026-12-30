from backend import exporter
from backend.demo import generate_demo
from tests.test_agent import HEAD, load, row


def upload(client, name, content):
    return client.post("/api/upload", files={"customers": (name, content)})


def test_bad_files_are_explained_and_keep_existing_data(client):
    load(client, row())
    for name, content in [("a.txt", b"x"), ("a.csv", b"foo,bar\n1,2\n"), ("a.xlsx", b"not excel"),
                          ("a.csv", HEAD.encode())]:
        r = upload(client, name, content)
        assert r.status_code == 400 and r.json()["detail"]
    assert client.get("/api/summary").json()["after"]["customers"] == 1


def test_skipped_rows_are_reported(client):
    result = load(client, row("A"), row("A"), row(""),
                  invoices="invoice_number,customer_id\nI1,A\nI1,A\nI2,NOPE\n")
    assert result["customers"] == 1 and result["invoices"] == 1 and result["skipped_count"] == 4


def test_no_simulated_reply_for_foreign_customer_with_a_demo_id(client):
    cid = next(iter(generate_demo()["inbox"]))
    load(client, row(cid, trn=""))
    assert client.post(f"/api/customers/{cid}/run").json()["status"] == "waiting_reply"


def test_formula_injection_is_neutralised(client):
    assert exporter._safe("=1+1") == "'=1+1" and exporter._safe("-10.00") == "-10.00"
    load(client, 'X1,"=HYPERLINK(""http://x"")",,,,AE,Dubai,Dubai,A,')
    assert b"'=HYPERLINK" in client.get("/api/export/customers.csv").content


def test_unknown_export_and_customer(client):
    assert client.get("/api/export/meta.csv").status_code == 404
    assert client.get("/api/customers/none").status_code == 404


def test_demo_data_shape():
    data = generate_demo()
    assert len(data["customers"]) == 100 and len(data["inbox"]) == 20
    assert all(c["trn"].startswith("999") or not c["trn"] for c in data["customers"])
    assert not {"owner", "partner"} & set(data["customers"][0])
