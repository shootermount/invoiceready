import { useState } from 'react'
import { Card, Empty, Loaded, PageTitle, Table, Td, time, useData } from '../ui'

export default function Journal({ version }) {
  const state = useData('/journal', version)
  const [actor, setActor] = useState('all')
  return (
    <>
      <PageTitle title="Journal">What the agent did, why, and what people decided. Newest first.</PageTitle>
      <Card extra={<label className="text-sm">Actor{' '}
        <select value={actor} onChange={(e) => setActor(e.target.value)} className="ml-1 rounded-lg border border-slate-300 px-2 py-1">
          {['all', 'agent', 'user', 'system'].map((a) => <option key={a}>{a}</option>)}</select></label>}>
        <Loaded state={state}>{(all) => {
          const rows = all.filter((j) => actor === 'all' || j.actor === actor)
          return rows.length === 0 ? <Empty>The journal is empty.</Empty> : (
            <Table head={['Time', 'Actor', 'Customer', 'Action', 'Details']}>
              {rows.map((j) => <tr key={j.id}><Td className="whitespace-nowrap text-slate-500">{time(j.ts)}</Td><Td>{j.actor}</Td>
                <Td>{j.customer_id && <a className="text-brand-dark underline" href={`#/customer/${encodeURIComponent(j.customer_id)}`}>{j.customer_id}</a>}</Td>
                <Td className="whitespace-nowrap">{j.action.replaceAll('_', ' ')}</Td><Td className="break-words">{j.details}</Td></tr>)}
            </Table>)
        }}</Loaded>
      </Card>
    </>
  )
}
