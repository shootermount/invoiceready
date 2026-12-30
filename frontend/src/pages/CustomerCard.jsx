import { useState } from 'react'
import { get, post } from '../api'
import { Button, Card, Empty, FIELD, Loaded, Status, Table, Td, time, useData, Value } from '../ui'

const CHANGE = { pending: 'Proposed', applied: 'Applied', rejected: 'Rejected', superseded: 'Replaced' }
const AMOUNTS = ['subtotal', 'vat', 'total']

function Message({ m }) {
  const [lang, setLang] = useState('en')
  const out = m.direction === 'out'
  const text = lang === 'ar' && m.body_ar ? m.body_ar : m.body_en
  return (
    <li className={`max-w-[85%] rounded-xl p-4 text-sm ${out ? 'ml-auto bg-blue-50' : 'bg-slate-100'}`}>
      <div className="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600">
        <strong>{out ? 'Agent' : 'Customer'}</strong>
        <span>{m.kind.replace('_', ' ')} · {out ? m.status : m.source === 'simulated' ? 'simulated reply' : m.source}</span>
        {m.source === 'llm' && <span>intro by local LLM</span>}<span>{time(m.created_at)}</span>
        {m.body_ar && (
          <span className="ml-auto flex gap-1">
            {['en', 'ar'].map((l) => <button key={l} type="button" aria-pressed={lang === l} onClick={() => setLang(l)}
              className={`rounded px-2 py-0.5 uppercase ${lang === l ? 'bg-brand-dark text-white' : 'bg-white'}`}>{l}</button>)}
          </span>)}
      </div>
      <p dir="auto" lang={lang} className="break-words whitespace-pre-line">{text}</p>
    </li>
  )
}

function Decision({ data, run, busy }) {
  const [note, setNote] = useState('')
  const pending = data.changes.filter((c) => c.status === 'pending')
  const id = data.customer.customer_id
  if (!pending.length || !['awaiting_approval', 'needs_human'].includes(data.case?.status)) return null
  const next = async () => {
    const list = await get('/customers').catch(() => [])
    const other = list.find((c) => c.case_status === 'awaiting_approval' && c.customer_id !== id)
    window.location.hash = other ? `#/customer/${encodeURIComponent(other.customer_id)}` : '#/'
  }
  const approve = (thenNext) => run('Applying and re-checking…',
    () => post(`/customers/${encodeURIComponent(id)}/approve`, { change_ids: pending.map((c) => c.id) }),
    (r) => (r.status === 'fixed' ? `${data.customer.name_en}: approved, all checks pass.` : 'Approved. Some problems are still open.'))
    .then((r) => r && thenNext && next())
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-200 pt-4">
      <Button kind="primary" disabled={!!busy} onClick={() => approve(false)}>Approve</Button>
      <Button disabled={!!busy} onClick={() => approve(true)}>Approve and open next</Button>
      <input aria-label="Reason for rejection" placeholder="Reason (optional)" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)}
        className="ml-auto rounded-lg border border-slate-300 px-3 py-2 text-sm" />
      <Button kind="danger" disabled={!!busy}
        onClick={() => run('Rejecting…', () => post(`/customers/${encodeURIComponent(id)}/reject`, { note }), 'Rejected. The data was not changed.')}>Reject</Button>
    </div>
  )
}

function ManualFix({ data, run, busy }) {
  const invoice = Object.fromEntries(data.invoices.map((i) => [String(i.id), i]))
  const targets = new Map()
  for (const i of data.issues.filter((i) => i.status === 'open')) {
    const fields = AMOUNTS.includes(i.field) ? AMOUNTS : ['trn', 'tin'].includes(i.field) ? ['trn', 'tin'] : [i.field]
    for (const field of fields) {
      const record = i.entity_type === 'customer' ? data.customer : invoice[i.entity_id]
      if (record) targets.set(`${i.entity_type}|${i.entity_id}|${field}`, {
        entity_type: i.entity_type, entity_id: i.entity_id, field, value: record[field] ?? '',
        label: `${i.entity_type === 'invoice' ? `${record.invoice_number || 'Invoice'} · ` : ''}${FIELD[field]}` })
    }
  }
  const [edits, setEdits] = useState({})
  if (!targets.size) return null
  const submit = (e) => {
    e.preventDefault()
    const changed = [...targets].filter(([k, t]) => edits[k] !== undefined && edits[k] !== t.value)
      .map(([k, { entity_type, entity_id, field }]) => ({ entity_type, entity_id, field, value: edits[k] }))
    run('Saving and re-checking…', () => post(`/customers/${encodeURIComponent(data.customer.customer_id)}/fix`, { edits: changed }),
      (r) => (r.status === 'fixed' ? 'Saved. All checks pass.' : 'Saved. Some problems are still open.')).then((r) => r && setEdits({}))
  }
  return (
    <details className="mt-4 border-t border-slate-200 pt-4 text-sm" open={data.case?.status === 'needs_human'}>
      <summary className="cursor-pointer font-medium">Fix manually</summary>
      <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-2">
        {[...targets].map(([k, t]) => (
          <label key={k}>{t.label}
            <input className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" maxLength={300}
              value={edits[k] ?? t.value} onChange={(e) => setEdits({ ...edits, [k]: e.target.value })} /></label>))}
        <div className="sm:col-span-2"><Button type="submit" disabled={!!busy || !Object.keys(edits).length}>Save and re-check</Button></div>
      </form>
    </details>
  )
}

function PasteReply({ id, run, busy }) {
  const [text, setText] = useState('')
  return (
    <form className="mt-4" onSubmit={(e) => { e.preventDefault(); run('Reading the reply…', () => post(`/customers/${encodeURIComponent(id)}/reply`, { text })).then((r) => r && setText('')) }}>
      <label className="text-sm">Paste the customer's reply
        <textarea rows="4" dir="auto" maxLength={10000} value={text} onChange={(e) => setText(e.target.value)} placeholder="TRN: …"
          className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
      <Button type="submit" className="mt-2" disabled={!!busy || !text.trim()}>Add reply</Button>
    </form>
  )
}

export default function CustomerCard({ id, version, run, busy }) {
  const state = useData(`/customers/${encodeURIComponent(id)}`, version)
  return <Loaded state={state}>{(data) => {
    const { customer: c, invoices, messages, changes, issues, journal } = data
    const status = c.merged_into ? 'merged' : data.case?.status ?? 'ready'
    const open = issues.filter((i) => i.status === 'open')
    const invoiceName = (x) => invoices.find((i) => String(i.id) === x)?.invoice_number || 'Invoice'
    const agentCanWork = ['found', 'message_drafted', 'waiting_reply', 'reply_received'].includes(status)
    const act = (path, label) => run(label, () => post(`/customers/${encodeURIComponent(id)}/${path}`), (r) => r.reason)
    return (
      <div className="space-y-5">
        <a href="#/customers" className="text-sm text-brand-dark underline">Back to customers</a>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold">{c.name_en || c.customer_id}</h1>
            <p dir="rtl" lang="ar" className="text-left text-slate-600">{c.name_ar}</p>
            <div className="mt-2 flex flex-wrap items-center gap-3 text-sm"><Status value={status} />
              <span className="text-slate-600">{c.merged_into ? `Merged into ${c.merged_into}` : data.case?.note}</span></div>
          </div>
          {agentCanWork && <div className="flex gap-2">
            <Button disabled={!!busy} onClick={() => act('step', 'Next step…')}>Next step</Button>
            <Button kind="primary" disabled={!!busy} onClick={() => act('run', 'The agent is working…')}>Run until decision</Button>
          </div>}
        </div>
        {data.duplicates.length > 0 && <p className="rounded-lg bg-amber-50 px-4 py-2.5 text-sm text-amber-900">
          This may be a duplicate record. <a className="underline" href="#/duplicates">Check duplicates</a> first.</p>}

        <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <div className="space-y-5">
            {(changes.length > 0 || open.length > 0) && (
              <Card title="Before and after">
                {changes.length === 0 ? <p className="text-sm text-slate-600">No proposal yet.</p> : (
                  <Table head={['Field', 'Before', 'After', 'Source', 'State']}>
                    {changes.map((x) => (
                      <tr key={x.id} className={['rejected', 'superseded'].includes(x.status) ? 'text-slate-500' : ''}>
                        <Td>{x.entity_type === 'invoice' && <span className="block text-xs text-slate-500">{invoiceName(x.entity_id)}</span>}{FIELD[x.field]}</Td>
                        <Td className="bg-red-50/50 pl-2"><Value>{x.old_value}</Value></Td><Td className="bg-green-50/60 pl-2 font-medium"><Value>{x.new_value}</Value></Td>
                        <Td className="pl-2">{x.source}</Td><Td>{CHANGE[x.status]}</Td>
                      </tr>))}
                  </Table>)}
                <Decision data={data} run={run} busy={busy} />
                {status !== 'fixed' && !c.merged_into && <ManualFix data={data} run={run} busy={busy} />}
              </Card>)}
            <Card title="Conversation" extra={<span className="text-xs text-slate-500">Simulated: nothing is sent</span>}>
              {messages.length === 0 ? <Empty>No messages yet.</Empty> : <ul className="space-y-3">{messages.map((m) => <Message key={m.id} m={m} />)}</ul>}
              {status === 'waiting_reply' && !data.simulated && <PasteReply id={id} run={run} busy={busy} />}
            </Card>
          </div>
          <div className="space-y-5">
            <Card title="Open problems">
              {open.length === 0 ? <p className="text-sm text-slate-600">None.</p> : (
                <ul className="list-disc space-y-1 pl-5 text-sm">{open.map((i) => <li key={i.id}>{i.entity_type === 'invoice' && `${invoiceName(i.entity_id)}: `}{i.message}</li>)}</ul>)}
            </Card>
            <Card title="Record">
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
                {['trn', 'tin', 'country_code', 'emirate', 'city', 'address', 'email'].map((f) => (
                  <div key={f} className="contents"><dt className="text-slate-500">{FIELD[f]}</dt><dd className="min-w-0"><Value>{c[f]}</Value></dd></div>))}
              </dl>
            </Card>
            <Card title="Invoices">
              {invoices.length === 0 ? <p className="text-sm text-slate-600">None.</p> : (
                <Table head={['Number', 'Date', 'Subtotal', 'VAT', 'Total']}>
                  {invoices.map((i) => <tr key={i.id} className="tabular-nums"><Td className="whitespace-nowrap">{i.invoice_number || '—'}</Td><Td className="whitespace-nowrap"><Value>{i.issue_date}</Value></Td>
                    <Td>{i.subtotal}</Td><Td>{i.vat}</Td><Td>{i.total}</Td></tr>)}
                </Table>)}
            </Card>
            <Card title="Journal">
              {journal.length === 0 ? <p className="text-sm text-slate-600">No events.</p> : (
                <ol className="space-y-2 text-sm">{journal.map((j) => <li key={j.id}><span className="font-medium">{j.action.replaceAll('_', ' ')}</span>
                  <span className="text-xs text-slate-500"> · {j.actor}</span><span className="block break-words text-slate-600">{j.details}</span></li>)}</ol>)}
            </Card>
          </div>
        </div>
      </div>
    )
  }}</Loaded>
}
