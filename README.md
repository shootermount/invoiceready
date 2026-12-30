# InvoiceReady

An AI agent that gets the customer data of UAE companies ready for e-invoicing. It checks customers and
invoices, asks customers for missing data (simulated), reads the replies, proposes corrections and re-checks
them. **Nothing changes until a person approves it.**

This is a prototype. The checks are a simplified subset, **not a full PINT AE validation**. No real messages are sent.

## Quick start

You need Python 3.11+ and Node.js 20.19+ (or 22.12+).

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
cd frontend; npm ci; npm run build; cd ..
.venv\Scripts\python -m backend.ml.train
.venv\Scripts\python app.py
```

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
(cd frontend && npm ci && npm run build)
.venv/bin/python -m backend.ml.train
.venv/bin/python app.py
```

Open http://127.0.0.1:8000. To use another port, set the `PORT` environment variable.
If you skip the training step, the model is trained the first time you load data.

The app has no login and listens on this computer only. Do not expose it to a network as it is.

## Demo scenario

1. **Overview**: click **Load demo data**, or upload `data/sample/customers.csv` and `data/sample/invoices.csv`
   (`data/sample/demo_workbook.xlsx` works too). Readiness is 80%: 100 customers, 20 with problems.
2. Click **Run agent**. It writes to 20 customers and reads their simulated replies. 17 cases stop at
   *Awaiting approval* and 3 at *Needs human* (no reply, not registered for VAT, invalid number twice).
3. Open **Review 17 proposals**. Check the conversation (EN/AR) and the before/after table, then **Approve and open next**.
   Readiness becomes 97%.
4. Open a *Needs human* customer and use **Fix manually**.
5. **Duplicates**: 5 pairs are real duplicates. The other 4 are lookalikes, there to show why a person decides.
6. **Journal** shows every step. **Export** gives an Excel workbook or CSV files.
7. **Reset** deletes everything.

## How the agent works

```
found -> message_drafted -> waiting_reply -> reply_received -> awaiting_approval -> fixed
              ^                  |                 |                   |
              +---- reminder ----+                 |                   +-- rejected --> needs_human
              +---- follow-up ---------------------+
```

After each step the agent chooses the next one:

| Situation | Decision |
|---|---|
| Reply solves every problem | Propose the changes and wait for approval |
| Reply is partial or has a bad value | Keep the valid part, send one follow-up that says what was wrong |
| No reply | Send one reminder, then `needs_human` |
| Two messages were not enough, customer refuses or is not VAT-registered | `needs_human` |
| Only we can know the value (invoice number) | `needs_human` at once |

Safeguards: proposed values are validated on a copy first; values nobody asked for are ignored; an approval is refused
if the proposal or the data has changed since it was shown; the agent code has no way to edit records itself.

Simulated replies exist only for the bundled sample customers. For your own data the case stops at *Waiting for
reply* and you paste the customer's reply into the card. The agent never makes up numbers.

## Checks

Plain code in `backend/validation.py`, settings in `backend/rules.yaml`:

- required customer and invoice fields
- TRN is 15 digits
- TIN is 10 digits and equals the start of the TRN
- country code is `AE`
- `subtotal + vat == total`, exact `Decimal` arithmetic
- amounts and dates have a valid format

## Duplicate model

`LogisticRegression` on 12 name-similarity features (English and Arabic). It only suggests pairs.

| Test set: 2,598 pairs, 558 companies | Precision | Recall | F1 | Lookalikes wrongly matched |
|---|---|---|---|---|
| LogisticRegression | 0.952 | 0.954 | 0.953 | 5.8% |
| rapidfuzz threshold (tuned on train) | 0.877 | 0.727 | 0.795 | 12.2% |

**These metrics are on synthetic distortions** of fictional names (LLC / L.L.C, typos, word order, abbreviations),
not on real-world duplicates. Real performance will differ. The table comes from
`backend/ml/artifacts/metrics.json`, which is rewritten by each training run.

Against leakage: companies are split into train and test before pairs are built, whole families of similar names
stay on one side, both thresholds are tuned on train only, and matching and non-matching pairs get the same noise.

## Data

- **Demo data is synthetic.** Names are invented, TRNs start with `999`, emails use the reserved `.example` domain.
- **Optional real names.** Put the Dubai Pulse file at `data/raw/trade_name.csv` and run
  `python -m backend.trade_names` to see its actual columns, then train again. Only `trade_name_en` and `trade_name_ar`
  are read, never owners or partners. Real names are used for training only and never appear in the demo.
  The file is ignored by git.
- **Your uploads** need `customer_id` and `name_en` for customers, `invoice_number` and `customer_id` for invoices.
  See `data/sample/` for all columns. Uploading replaces the current data. It is stored in `data/invoiceready.db`.

## Local LLM (optional)

Without it everything works on templates and regular expressions. With [Ollama](https://ollama.com):

```
ollama pull llama3.2
```

Restart is not needed; the page footer shows whether the model is in use. It does two things: rewords the opening
sentence of the English message, and looks for values the parser missed. A value is accepted only if it literally
appears in the reply. Settings: `OLLAMA_MODEL`, `OLLAMA_URL`, `INVOICEREADY_LLM=off`.

## Tests

```
.venv\Scripts\python -m pytest
```

Optional browser run of the whole demo (needs Chrome): `pip install playwright`, then `python scripts/e2e.py`.

## Structure

```
app.py                 starts the server
backend/               API, agent, checks, import/export
backend/ml/            pairs, features, training, metrics
frontend/              React + Vite + Tailwind
data/sample/           synthetic files for upload
tests/                 pytest
```

For frontend development run `python app.py` and, in another terminal, `npm run dev` in `frontend/`.

If training is slow on Windows, Smart App Control may be blocking the compiled part of rapidfuzz. It then uses its
Python version: same results, only slower.
