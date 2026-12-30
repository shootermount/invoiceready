import { useState } from 'react'
import { Card, Empty, Loaded, PageTitle, Status, Table, Td, useData } from '../ui'

const RANK = ['awaiting_approval', 'needs_human', 'reply_received', 'waiting_reply', 'message_drafted', 'found', 'fixed', 'ready', 'merged']
const statusOf = (c) => (c.merged_into ? 'merged' : c.case_status ?? 'ready')

export default function Customers({ version }) {
  const state = useData('/customers', version)
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('all')
  const field = 'rounded-lg border border-slate-300 px-3 py-1.5 text-sm'
  return (
    <>
      <PageTitle title="Customers">Customers that need your decision come first.</PageTitle>
      <Card>
        <div className="mb-3 flex flex-wrap gap-3">
          <input type="search" aria-label="Search customers" placeholder="Search by name, ID or TRN" className={`${field} w-64`}
            value={query} onChange={(e) => setQuery(e.target.value)} />
          <select aria-label="Status" className={field} value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="all">All statuses</option>{RANK.map((s) => <option key={s} value={s}>{s.replaceAll('_', ' ')}</option>)}
          </select>
        </div>
        <Loaded state={state}>{(all) => {
          const q = query.trim().toLowerCase()
          const rows = all.filter((c) => (status === 'all' || statusOf(c) === status) &&
            `${c.name_en} ${c.name_ar} ${c.customer_id} ${c.trn}`.toLowerCase().includes(q))
            .sort((a, b) => RANK.indexOf(statusOf(a)) - RANK.indexOf(statusOf(b)) || a.customer_id.localeCompare(b.customer_id))
          return rows.length === 0 ? <Empty>No customers to show.</Empty> : (
            <>
              <Table head={['ID', 'Name', 'Status', 'Open issues', 'Invoices', 'Last step']}>
                {rows.slice(0, 300).map((c) => (
                  <tr key={c.customer_id}>
                    <Td>{c.customer_id}</Td>
                    <Td><a className="text-brand-dark underline" href={`#/customer/${encodeURIComponent(c.customer_id)}`}>{c.name_en || 'No name'}</a></Td>
                    <Td><Status value={statusOf(c)} /></Td><Td className="tabular-nums">{c.open_issues}</Td>
                    <Td className="tabular-nums">{c.invoices}</Td><Td className="text-slate-600">{c.note}</Td>
                  </tr>))}
              </Table>
              {rows.length > 300 && <p className="mt-3 text-sm text-slate-500">Showing 300 of {rows.length}. Use the search to narrow the list.</p>}
            </>)
        }}</Loaded>
      </Card>
    </>
  )
}
