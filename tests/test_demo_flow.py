"""The demo scenario from upload to export."""
import io

import pandas as pd
import pytest

from backend.config import SAMPLE_DIR
from backend.demo import generate_demo


def run_demo(client):
    s = client.get("/api/summary").json()
    assert (s["before"]["customers"], s["before"]["ready"], s["before"]["percent"]) == (100, 80, 80.0)
    assert s["cases"] == {"found": 20}

    client.post("/api/agent/run-all")
    s = client.get("/api/summary").json()
    assert s["after"]["ready"] == 80  # nothing changes before approval
    assert s["cases"] == {"awaiting_approval": 17, "needs_human": 3}

    for c in client.get("/api/customers").json():
        if c["case_status"] == "awaiting_approval":
            changes = client.get(f"/api/customers/{c['customer_id']}").json()["changes"]
            ids = [x["id"] for x in changes if x["status"] == "pending"]
            r = client.post(f"/api/customers/{c['customer_id']}/approve", json={"change_ids": ids})
            assert r.json()["status"] == "fixed"

    s = client.get("/api/summary").json()
    assert s["after"]["ready"] == 97 and s["before"]["ready"] == 80

    # All five planted duplicates are suggested; a person merges them.
    pending = [d for d in client.get("/api/duplicates").json() if d["status"] == "pending"]
    truth = {(a, b) for b, a in generate_demo()["duplicate_of"].items()}
    planted = [d for d in pending if (d["a_id"], d["b_id"]) in truth]
    assert len(planted) == 5
    assert len(pending) <= 12  # some lookalikes are expected, but not a flood
    for d in planted:
        assert client.post(f"/api/duplicates/{d['id']}/merge", json={"survivor": d["a_id"]}).status_code == 200
    s = client.get("/api/summary").json()
    assert s["after"]["customers"] == 95 and s["after"]["ready"] == 92
    assert s["after"]["invoices"] == s["before"]["invoices"]

    book = pd.read_excel(io.BytesIO(client.get("/api/export/invoiceready.xlsx").content), sheet_name=None, dtype=str)
    assert len(book["customers"]) == 95 and (book["customers"]["ready"] == "yes").sum() == 92
    assert len(book["merged"]) == 5 and len(book["open_issues"]) > 0 and len(book["changes"]) >= 17
    csv = pd.read_csv(io.BytesIO(client.get("/api/export/customers.csv").content), dtype=str)
    assert csv.trn.dropna().str.len().max() == 15 and csv.name_ar.str.contains("ال|لل").any()


def test_demo_button(demo):
    run_demo(demo)
    assert demo.post("/api/reset").status_code == 200
    assert demo.get("/api/summary").json()["has_data"] is False


@pytest.mark.parametrize("kind", ["csv", "xlsx"])
def test_sample_files(client, kind):
    if kind == "csv":
        files = {k: (f"{k}.csv", (SAMPLE_DIR / f"{k}.csv").read_bytes()) for k in ("customers", "invoices")}
    else:
        files = {"customers": ("demo.xlsx", (SAMPLE_DIR / "demo_workbook.xlsx").read_bytes())}
    r = client.post("/api/upload", files=files)
    assert r.status_code == 200 and r.json()["skipped"] == []
    run_demo(client)
