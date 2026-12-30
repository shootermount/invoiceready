import { useState } from 'react'
import { Card, Empty, FIELD, Loaded, PageTitle, Status, Table, Td, useData, Value } from '../ui'

export default function Issues({ version }) {
  const state = useData('/issues', version)
  const [show, setShow] = useState('open')
  return (
    <>
      <PageTitle title="Issues">Every value that failed a check. Open a customer to see the conversation and the proposal.</PageTitle>
      <Card extra={
        <label className="text-sm">Show{' '}
          <select value={show} onChange={(e) => setShow(e.target.value)} className="ml-1 rounded-lg border border-slate-300 px-2 py-1">
            <option value="open">Open</option><option value="resolved">Resolved</option><option value="all">All</option>
          </select></label>}>
        <Loaded state={state}>{(all) => {
          const rows = all.filter((i) => show === 'all' || i.status === show)
          return rows.length === 0 ? <Empty>No {show === 'all' ? '' : show} issues.</Empty> : (
            <Table head={['Customer', 'Record', 'Field', 'Problem', 'Value', 'Issue', 'Case']}>
              {rows.map((i) => (
                <tr key={i.id}>
                  <Td><a className="text-brand-dark underline" href={`#/customer/${encodeURIComponent(i.customer_id)}`}>{i.name_en || i.customer_id}</a>
                    <span className="block text-xs text-slate-500">{i.customer_id}</span></Td>
                  <Td className="whitespace-nowrap">{i.entity_type === 'customer' ? 'Customer' : i.invoice_number || 'Invoice'}</Td>
                  <Td className="whitespace-nowrap">{FIELD[i.field]}</Td><Td>{i.message}</Td><Td><Value>{i.value}</Value></Td>
                  <Td>{i.status === 'open' ? 'Open' : 'Resolved'}</Td><Td><Status value={i.case_status} /></Td>
                </tr>))}
            </Table>)
        }}</Loaded>
      </Card>
    </>
  )
}
