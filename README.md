# InvoiceReady

**An AI agent that gets customer data ready for e-invoicing in the UAE.**

An e-invoice needs correct customer data: tax numbers, address, country code, totals that add up. In many companies
this data is incomplete, and fixing it means writing to customers one by one.

InvoiceReady finds the problems, asks the customers, reads their replies and proposes corrections.
**A person approves every change.**

**[Watch the 2-minute demo video] https://drive.google.com/file/d/17Zrt7CLV5-UnJdDZFAbUYshZKBUJJgCB/view?usp=sharing**

In the demo, 20 of 100 customers have problems. The agent brings 17 of them to a ready-to-approve correction and hands
3 to a person. Readiness goes from **80% to 97%**.

## See it in 3 minutes

[Install and start the app](#install-and-start), open http://127.0.0.1:8000 and follow these steps:

1. Click **Load demo data**. Readiness is 80%.
2. Click **Run agent**. It writes to 20 customers and processes their simulated replies.
3. Click **Review 17 proposal(s)** and open a customer. You see the conversation in English and Arabic, and each value
   before and after. Click **Approve and open next** until none are left. Readiness becomes 97%.
4. In **Customers**, filter by *needs human*. These are the cases the agent gave up on, with the reason: no reply, not
   registered for VAT, or a wrong number twice.
5. Open **Duplicates**. The model suggests 9 pairs: 5 are real duplicates and 4 are only similar names. That is why
   a person decides.
6. **Journal** shows every step and its reason. **Export** gives the result in Excel or CSV.

## What makes it an agent

It is not a fixed script. After each step it looks at the result and chooses what to do next:

| What happened | What the agent does |
|---|---|
| The reply solves every problem | Proposes the changes and waits for approval |
| The reply is partial or has a wrong value | Keeps the valid part and sends one follow-up saying what was wrong |
| No reply | Sends one reminder, then calls a person |
| The customer refuses or is not registered for VAT | Calls a person |
| The data is something only we can know | Calls a person at once, without bothering the customer |

```
found -> message_drafted -> waiting_reply -> reply_received -> awaiting_approval -> fixed / needs_human
```

## Why it can be trusted

- **Rules, not AI, decide what is valid.** TRN is 15 digits. TIN is 10 digits and matches the start of the TRN. The
  country code is AE. Subtotal + VAT equals the total exactly. Required fields are listed in
  [rules.yaml](backend/rules.yaml).
- **The agent cannot change data.** It can only propose. Each proposal is tested on a copy first.
- **It does not invent values.** A value comes from the customer's reply or is calculated from it, for example the TIN
  from the TRN. Values nobody asked for are ignored.
- **Everything is recorded** in the journal: agent steps and human decisions.

## Duplicate detection

A logistic regression model compares English and Arabic company names on 12 similarity features. We compared it with
the simple alternative, a single rapidfuzz similarity threshold:

| | Precision | Recall | F1 | Similar but different companies wrongly matched |
|---|---|---|---|---|
| **Our model** | **0.952** | **0.954** | **0.953** | **5.8%** |
| rapidfuzz threshold | 0.877 | 0.727 | 0.795 | 12.2% |

Test set: 2,598 pairs from 558 companies that were not used in training. **These are synthetic distortions of
fictional names** (LLC / L.L.C, typos, word order, abbreviations), so results on real data will differ.

To keep the comparison fair, companies are split into train and test before pairs are built, similar names stay on the
same side, and both thresholds are tuned on the training part only.

## What is real and what is simulated

| Works now | Simulated or limited |
|---|---|
| CSV and Excel upload, checks, export | Demo companies, tax numbers and invoices are synthetic |
| Agent decisions, English and Arabic messages, reply reading | Messages are not sent; demo customers' replies are simulated |
| Duplicate model, merging, journal | Checks are a simplified subset, **not a full PINT AE validation** |
| Your own files: paste a customer's reply into the card | No login or user roles; runs on one computer |

## Technology

Python, FastAPI, SQLite, pandas, scikit-learn, rapidfuzz. React, Vite, Tailwind. Optional local LLM through Ollama.
The app runs on your computer and needs no paid services or API keys.

## Install and start

You need Python 3.11+ and Node.js 20.19+ (or 22.12+).

**Windows (PowerShell)**

```powershell
git clone https://github.com/shootermount/invoiceready.git
cd invoiceready
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
cd frontend; npm ci; npm run build; cd ..
.venv\Scripts\python -m backend.ml.train
.venv\Scripts\python app.py
```

**macOS / Linux**

```bash
git clone https://github.com/shootermount/invoiceready.git
cd invoiceready
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
(cd frontend && npm ci && npm run build)
.venv/bin/python -m backend.ml.train
.venv/bin/python app.py
```

Then open http://127.0.0.1:8000.

<details>
<summary>Your own data, local LLM, real trade names</summary>

**Your own data.** Customers need `customer_id` and `name_en`; invoices need `invoice_number` and `customer_id`. See
[data/sample](data/sample) for all columns. An upload replaces the current data.

**Local LLM (optional).** Without it the app uses templates and regular expressions. With [Ollama](https://ollama.com)
running, `ollama pull llama3.2` is enough; the page footer shows whether the model is in use. It rewords the opening
sentence of English messages and reads replies the parser could not understand. A value is accepted only if it appears
in the reply. Settings: `OLLAMA_MODEL`, `OLLAMA_URL`, `INVOICEREADY_LLM=off`.

**Real trade names (optional).** Put the Dubai Pulse file at `data/raw/trade_name.csv`, run
`python -m backend.trade_names` to see its columns, then train again. Only `trade_name_en` and `trade_name_ar` are
read, never owners or partners. Real names are used for training only and never appear in the demo.

**Slow training on Windows.** Smart App Control may block the compiled part of rapidfuzz. It then uses its slower
Python version.
</details>

<details>
<summary>Tests and code structure</summary>

```
.venv\Scripts\python -m pytest
```

The tests cover the checks, reply reading, agent decisions, the model and the whole demo from upload to export.
Optional browser run of the demo (needs Chrome): `pip install playwright`, then `python scripts/e2e.py`.

```
app.py          starts the server
backend/        API, agent, checks, import and export
backend/ml/     training pairs, features, model, metrics
frontend/       React interface
data/sample/    synthetic files for upload
tests/          pytest
```
</details>

## Authors

[shootermount](https://github.com/shootermount), [loveyourz-s](https://github.com/loveyourz-s),
[Aru537](https://github.com/Aru537)
