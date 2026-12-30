import { useState } from 'react'
import { post } from '../api'
import { Button, Card, Empty, FIELD, Loaded, PageTitle, Table, Td, useData, Value } from '../ui'

const pct = (x) => `${(100 * x).toFixed(1)}%`

function Pair({ d, run, busy }) {
  const [survivor, setSurvivor] = useState(d.suggested_survivor)
  const loser = survivor === d.a_id ? d.b_id : d.a_id
  return (
    <Card title={`Match probability ${pct(d.probability)}`} extra={<span className="text-sm text-slate-500">rapidfuzz score {pct(d.rapidfuzz)}</span>}>
      <Table head={['', 'Keep this record', 'Keep this record']}>
        <tr><Td />{[d.a, d.b].map((c) => (
          <Td key={c.customer_id}><label className="flex gap-2 font-medium">
            <input type="radio" name={`s${d.id}`} checked={survivor === c.customer_id} onChange={() => setSurvivor(c.customer_id)} />{c.customer_id}</label></Td>))}</tr>
        {['name_en', 'name_ar', 'trn', 'tin', 'country_code', 'city', 'address'].map((f) => (
          <tr key={f}><Td className="whitespace-nowrap text-slate-500">{FIELD[f]}</Td>
            {[d.a, d.b].map((c) => <Td key={c.customer_id} className={`w-2/5 ${d.a[f] !== d.b[f] ? 'bg-amber-50 pl-2' : 'pl-2'}`}><Value>{c[f]}</Value></Td>)}</tr>))}
      </Table>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button kind="primary" disabled={!!busy} onClick={() => run('Merging…', () => post(`/duplicates/${d.id}/merge`, { survivor }), `${loser} was merged into ${survivor}.`)}>
          Merge {loser} into {survivor}</Button>
        <Button disabled={!!busy} onClick={() => run('Saving…', () => post(`/duplicates/${d.id}/reject`), 'Kept as different companies.')}>Different companies</Button>
      </div>
    </Card>
  )
}

function Metrics({ version }) {
  const state = useData('/ml/metrics', version)
  return (
    <Card title="How good is the model?">
      <Loaded state={state}>{(m) => (
        <>
          <Table head={['Method', 'Precision', 'Recall', 'F1', 'Lookalikes wrongly matched', 'Threshold']}>
            {[['LogisticRegression', m.model], ['rapidfuzz threshold', m.baseline]].map(([name, r]) => (
              <tr key={name} className="tabular-nums"><Td>{name}</Td><Td>{pct(r.precision)}</Td><Td>{pct(r.recall)}</Td><Td>{pct(r.f1)}</Td>
                <Td>{pct(r.hard_negative_error_rate)}</Td><Td>{r.threshold.toFixed(2)}</Td></tr>))}
          </Table>
          <p className="mt-3 text-sm text-slate-600">{m.note} Test set: {m.test.pairs} pairs from {m.test.companies} companies that were not used in training ({m.source}).</p>
        </>)}</Loaded>
    </Card>
  )
}

export default function Duplicates({ version, run, busy, summary }) {
  const state = useData('/duplicates', version)
  return (
    <>
      <PageTitle title="Duplicates">The model compares company names and suggests pairs. You decide whether to merge. Differences are highlighted.</PageTitle>
      <div className="space-y-5">
        {summary?.has_data && <Loaded state={state}>{(all) => {
          const pending = all.filter((d) => d.status === 'pending')
          const done = all.filter((d) => d.status !== 'pending')
          return (
            <>
              {pending.length === 0 ? <Card><Empty>No suggestions are waiting.</Empty></Card> : pending.map((d) => <Pair key={d.id} d={d} run={run} busy={busy} />)}
              {done.length > 0 && <Card title="Decided">
                <ul className="space-y-1 text-sm">{done.map((d) => <li key={d.id}>{d.a.name_en} ({d.a_id}) and {d.b.name_en} ({d.b_id}): {
                  { merged: `merged into ${d.survivor}`, rejected: 'different companies', obsolete: 'closed, one record was merged elsewhere' }[d.status]}</li>)}</ul></Card>}
            </>)
        }}</Loaded>}
        <Metrics version={0} />
      </div>
    </>
  )
}
