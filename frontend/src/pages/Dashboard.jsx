import { useState } from 'react'
import { post, upload } from '../api'
import { Button, Card, FIELD, Status, STATUS_ORDER, Table, Td } from '../ui'

const CODE = {
  required_missing: 'missing', trn_format: 'not 15 digits', tin_format: 'not 10 digits', tin_trn_mismatch: 'does not match TRN',
  country_code: 'is not AE', total_mismatch: 'does not add up', amount_format: 'is not an amount', date_format: 'is not a valid date',
}

function Meter({ label, value }) {
  return (
    <div>
      <p className="text-sm text-slate-600">{label}</p>
      <p className="mt-1 text-4xl font-semibold">{value.percent}%</p>
      <div className="mt-3 h-2 overflow-hidden rounded-full bg-blue-100" role="meter" aria-label={`Readiness ${label}`}
        aria-valuenow={value.percent} aria-valuemin="0" aria-valuemax="100">
        <div className="h-full rounded-full bg-brand" style={{ width: `${value.percent}%` }} />
      </div>
      <p className="mt-2 text-sm text-slate-600">{value.ready} of {value.customers} customers ready</p>
      <p className="text-sm text-slate-600">{value.invoices_ready} of {value.invoices} invoices ready ({value.invoices_percent}%)</p>
    </div>
  )
}

/** Own label instead of the native control, whose text follows the browser language. */
function FileInput({ label, name, file, onPick }) {
  return (
    <label className="block cursor-pointer text-sm">{label}
      <input name={name} type="file" accept=".csv,.xlsx" className="peer sr-only" onChange={(e) => onPick(e.target.files[0] ?? null)} />
      <span className="mt-1 flex items-center overflow-hidden rounded-lg border border-slate-300 peer-focus-visible:outline-2 peer-focus-visible:outline-brand">
        <span className="bg-slate-100 px-3 py-2 whitespace-nowrap">Choose file</span>
        <span className="truncate px-3 text-slate-600">{file ? file.name : 'No file chosen'}</span>
      </span>
    </label>
  )
}

function Upload({ run, busy, confirmReplace }) {
  const [customers, setCustomers] = useState(null)
  const [invoices, setInvoices] = useState(null)
  const [skipped, setSkipped] = useState([])
  const submit = async (e) => {
    e.preventDefault()
    if (!confirmReplace()) return
    const form = new FormData()
    form.append('customers', customers)
    if (invoices) form.append('invoices', invoices)
    const r = await run('Checking the files…', () => upload(form), (r) =>
      `Loaded ${r.customers} customers and ${r.invoices} invoices.${r.skipped_count ? ` ${r.skipped_count} rows were skipped.` : ''}`)
    setSkipped(r?.skipped ?? [])
  }
  return (
    <Card title="Upload your data">
      <form onSubmit={submit} className="grid items-end gap-4 md:grid-cols-[1fr_1fr_auto]">
        <FileInput label="Customers (CSV or Excel)" name="customers" file={customers} onPick={setCustomers} />
        <FileInput label="Invoices (optional)" name="invoices" file={invoices} onPick={setInvoices} />
        <Button kind="primary" type="submit" disabled={!customers || !!busy}>Upload and check</Button>
      </form>
      <p className="mt-3 text-xs text-slate-500">One Excel workbook with “customers” and “invoices” sheets also works. Data stays on this computer.</p>
      {skipped.length > 0 && (
        <details className="mt-3 text-sm" open><summary>Skipped rows</summary>
          <ul className="mt-1 list-disc pl-5 text-slate-700">{skipped.map((s, i) => <li key={i}>{s}</li>)}</ul></details>
      )}
    </Card>
  )
}

export default function Dashboard({ summary, run, busy, loadDemo, confirmReplace }) {
  const uploadCard = <Upload run={run} busy={busy} confirmReplace={confirmReplace} />
  if (!summary) return null
  if (!summary.has_data) {
    return (
      <div className="space-y-5">
        <Card>
          <h1 className="text-2xl font-semibold">Get customer data ready for UAE e-invoicing</h1>
          <p className="mt-2 max-w-2xl text-slate-600">
            Load customers and invoices. InvoiceReady checks them, drafts questions to customers, reads the replies and
            proposes corrections. Nothing changes until you approve it.
          </p>
          <Button kind="primary" className="mt-4" onClick={loadDemo} disabled={!!busy}>Load demo data</Button>
        </Card>
        {uploadCard}
      </div>
    )
  }
  const { before, after, cases, issues } = summary
  const active = ['found', 'message_drafted', 'waiting_reply', 'reply_received'].reduce((n, s) => n + (cases[s] ?? 0), 0)
  const max = Math.max(1, ...issues.map((i) => i.total))
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card title="Readiness" extra={<span className="text-sm text-slate-500">{summary.source}</span>}>
          <div className="grid gap-6 sm:grid-cols-2"><Meter label="Before" value={before} /><Meter label="Now" value={after} /></div>
          {after.customers < before.customers && (
            <p className="mt-4 text-xs text-slate-500">{before.customers - after.customers} duplicate record(s) merged, so the number of customers is lower.</p>)}
        </Card>
        <Card title="Agent" extra={
          <Button kind="primary" disabled={!!busy || !active}
            onClick={() => run('The agent is working…', () => post('/agent/run-all'), (r) => `Agent processed ${r.processed} customers.`)}>
            Run agent</Button>}>
          <ul className="space-y-2">
            {STATUS_ORDER.map((s) => (
              <li key={s} className="flex items-center justify-between text-sm"><Status value={s} /><span className="tabular-nums">{cases[s] ?? 0}</span></li>))}
          </ul>
          <p className="mt-4 text-sm text-slate-600">
            {cases.awaiting_approval ? <a className="text-brand-dark underline" href="#/customers">Review {cases.awaiting_approval} proposal(s)</a>
              : active ? 'The agent contacts customers (simulated) and stops when it needs your decision.' : 'No proposals are waiting for you.'}
          </p>
        </Card>
      </div>
      <Card title="Problems by type" extra={<a className="text-sm text-brand-dark underline" href="#/issues">All issues</a>}>
        {issues.length === 0 ? <p className="text-sm text-slate-600">No problems found.</p> : (
          <Table head={['Problem', '', 'Open now', 'Found in total']}>
            {issues.map((i) => (
              <tr key={i.code + i.field} title={`${FIELD[i.field]}: ${i.open} open of ${i.total}`}>
                <Td className="whitespace-nowrap">{FIELD[i.field]} {CODE[i.code]}</Td>
                <Td className="w-1/2"><div className="mt-1.5 h-2 rounded-r bg-blue-100" style={{ width: `${(100 * i.total) / max}%` }}>
                  <div className="h-full rounded-r bg-brand" style={{ width: `${(100 * i.open) / i.total}%` }} /></div></Td>
                <Td className="tabular-nums">{i.open}</Td><Td className="tabular-nums">{i.total}</Td>
              </tr>))}
          </Table>)}
      </Card>
      {uploadCard}
    </div>
  )
}
