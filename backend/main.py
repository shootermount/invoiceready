"""HTTP API. Also serves the built frontend, so the whole app runs on one port."""
import json
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, config, db, exporter, llm, service
from .demo import generate_demo
from .importer import ImportProblem, load_dataset, parse_upload
from .ml.model import get_metrics


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init()
    yield


app = FastAPI(title="InvoiceReady", lifespan=lifespan)


@app.exception_handler(service.Conflict)
def _conflict(_: Request, e: service.Conflict):
    return JSONResponse({"detail": str(e)}, 409)


@app.exception_handler(service.NotFound)
def _not_found(_: Request, e: service.NotFound):
    return JSONResponse({"detail": str(e)}, 404)


@app.exception_handler(ImportProblem)
def _bad_file(_: Request, e: ImportProblem):
    return JSONResponse({"detail": str(e)}, 400)


# ---------- data ----------

@app.post("/api/demo")
def load_demo():
    data = generate_demo()
    return load_dataset(data["customers"], data["invoices"], "Demo data")


@app.post("/api/upload")
def upload(customers: UploadFile = File(...), invoices: UploadFile | None = File(None)):
    def content(f):
        return f.filename or "", f.file.read(config.MAX_UPLOAD_BYTES + 1)
    c, i = parse_upload(content(customers), content(invoices) if invoices and invoices.filename else None)
    return load_dataset(c, i, customers.filename or "Upload")


@app.post("/api/reset")
def reset():
    with db.tx() as con:
        db.clear(con)
    return {"ok": True}


@app.get("/api/summary")
def summary():
    with db.read() as con:
        meta = {r["key"]: r["value"] for r in db.rows(con, "SELECT * FROM meta")}
        return {
            "has_data": bool(meta), "source": meta.get("source"),
            "before": json.loads(meta["before"]) if meta else None,
            "after": service.readiness(con) if meta else None,
            "issues": db.rows(con, """SELECT code, field, COUNT(*) total, SUM(status='open') open FROM issues
                                      GROUP BY code, field ORDER BY total DESC, field"""),
            "cases": {r["status"]: r["n"] for r in
                      db.rows(con, "SELECT status, COUNT(*) n FROM cases GROUP BY status")},
            "duplicates_pending": db.one(con, "SELECT COUNT(*) n FROM duplicates WHERE status='pending'")["n"],
            "llm": {"available": llm.available(), "model": config.OLLAMA_MODEL},
        }


@app.get("/api/issues")
def issues():
    with db.read() as con:
        return db.rows(con, """SELECT s.*, c.name_en, k.status AS case_status, i.invoice_number FROM issues s
            JOIN customers c USING (customer_id) LEFT JOIN cases k USING (customer_id)
            LEFT JOIN invoices i ON s.entity_type='invoice' AND s.entity_id=CAST(i.id AS TEXT)
            ORDER BY s.status='resolved', s.customer_id, s.id""")


@app.get("/api/customers")
def customers():
    with db.read() as con:
        return db.rows(con, """SELECT c.*, k.status AS case_status, k.note, (SELECT COUNT(*) FROM issues s
            WHERE s.customer_id=c.customer_id AND s.status='open') open_issues,
            (SELECT COUNT(*) FROM invoices i WHERE i.customer_id=c.customer_id) invoices
            FROM customers c LEFT JOIN cases k USING (customer_id) ORDER BY c.customer_id""")


@app.get("/api/customers/{cid}")
def customer(cid: str):
    with db.read() as con:
        return {
            "customer": service.get_customer(con, cid), "invoices": service.get_invoices(con, cid),
            "case": db.one(con, "SELECT * FROM cases WHERE customer_id=?", cid),
            "issues": db.rows(con, "SELECT * FROM issues WHERE customer_id=? ORDER BY id", cid),
            "messages": db.rows(con, "SELECT * FROM messages WHERE customer_id=? ORDER BY id", cid),
            "changes": db.rows(con, "SELECT * FROM changes WHERE customer_id=? ORDER BY id", cid),
            "journal": db.rows(con, "SELECT * FROM journal WHERE customer_id=? ORDER BY id", cid),
            "simulated": bool(db.one(con, "SELECT 1 x FROM simulated_inbox WHERE customer_id=?", cid)),
            "duplicates": db.rows(con, "SELECT * FROM duplicates WHERE status='pending' AND ? IN (a_id, b_id)", cid),
        }


# ---------- agent ----------

class ReplyIn(BaseModel):
    text: str = Field(max_length=10_000)


class ApproveIn(BaseModel):
    change_ids: list[int]


class RejectIn(BaseModel):
    note: str = Field("", max_length=500)


class Edit(BaseModel):
    entity_type: Literal["customer", "invoice"]
    entity_id: str
    field: str
    value: str = Field(max_length=300)


class FixIn(BaseModel):
    edits: list[Edit]


@app.post("/api/customers/{cid}/step")
def agent_step(cid: str):
    with db.tx() as con:
        return agent.step(con, cid)


@app.post("/api/customers/{cid}/run")
def agent_run(cid: str):
    with db.tx() as con:
        return agent.run_until_blocked(con, cid)


@app.post("/api/agent/run-all")
def agent_run_all():
    with db.read() as con:
        ids = [r["customer_id"] for r in db.rows(con, "SELECT customer_id FROM cases WHERE status NOT IN "
               "('fixed','needs_human','awaiting_approval') ORDER BY customer_id")]
    counts: dict[str, int] = {}
    for cid in ids:
        with db.tx() as con:
            if not db.one(con, "SELECT 1 x FROM cases WHERE customer_id=?", cid):
                continue  # data was reset meanwhile
            status = agent.run_until_blocked(con, cid)["status"]
        counts[status] = counts.get(status, 0) + 1
    return {"processed": len(ids), "result": counts}


@app.post("/api/customers/{cid}/reply")
def paste_reply(cid: str, body: ReplyIn):
    with db.tx() as con:
        agent.add_reply(con, cid, body.text, "pasted by user")
        return agent.run_until_blocked(con, cid)


@app.post("/api/customers/{cid}/approve")
def approve(cid: str, body: ApproveIn):
    with db.tx() as con:
        agent.approve(con, cid, body.change_ids)
        return {"status": agent.get_case(con, cid)["status"]}


@app.post("/api/customers/{cid}/reject")
def reject(cid: str, body: RejectIn):
    with db.tx() as con:
        agent.reject(con, cid, body.note.strip())
        return {"status": agent.get_case(con, cid)["status"]}


@app.post("/api/customers/{cid}/fix")
def fix(cid: str, body: FixIn):
    with db.tx() as con:
        agent.manual_fix(con, cid, [e.model_dump() for e in body.edits])
        return {"status": agent.get_case(con, cid)["status"]}


# ---------- duplicates ----------

class MergeIn(BaseModel):
    survivor: str


@app.get("/api/duplicates")
def duplicates():
    with db.read() as con:
        result = db.rows(con, "SELECT * FROM duplicates ORDER BY status<>'pending', probability DESC")
        for d in result:
            d["a"], d["b"] = service.get_customer(con, d["a_id"]), service.get_customer(con, d["b_id"])
        return result


@app.post("/api/duplicates/{dup_id}/merge")
def merge(dup_id: int, body: MergeIn):
    with db.tx() as con:
        service.merge_duplicate(con, dup_id, body.survivor)
    return {"ok": True}


@app.post("/api/duplicates/{dup_id}/reject")
def reject_duplicate(dup_id: int):
    with db.tx() as con:
        service.reject_duplicate(con, dup_id)
    return {"ok": True}


@app.get("/api/ml/metrics")
def ml_metrics():
    return get_metrics()


# ---------- journal and export ----------

@app.get("/api/journal")
def journal():
    with db.read() as con:
        return db.rows(con, "SELECT * FROM journal ORDER BY id DESC LIMIT 2000")


@app.get("/api/export/{filename}")
def export(filename: str):
    name, _, ext = filename.rpartition(".")
    if filename == "invoiceready.xlsx":
        data, media = exporter.to_xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif ext == "csv" and name in exporter.QUERIES:
        data, media = exporter.to_csv(name), "text/csv; charset=utf-8"
    else:
        raise HTTPException(404, "Unknown export")
    return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


if config.FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIST, html=True), name="frontend")
