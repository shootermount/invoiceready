import { Card, Empty, PageTitle } from '../ui'

const FILES = [
  ['invoiceready.xlsx', 'Everything in one Excel workbook'], ['customers.csv', 'Corrected customers, with a “ready” column'],
  ['invoices.csv', 'Corrected invoices, with a “ready” column'], ['changes.csv', 'Approved changes: before and after'],
  ['open_issues.csv', 'Problems that are still open'], ['journal.csv', 'Full journal'],
]

export default function Export({ summary }) {
  const open = summary?.after ? summary.after.customers - summary.after.ready : 0
  return (
    <>
      <PageTitle title="Export">Download the current data. Merged duplicates are left out of the customer list.</PageTitle>
      <Card>
        {!summary?.has_data ? <Empty>Load data first.</Empty> : (
          <>
            {open > 0 && <p className="mb-4 rounded-lg bg-amber-50 px-4 py-2.5 text-sm text-amber-900">{open} customer(s) are not ready yet. They are exported with ready = no.</p>}
            <ul className="divide-y divide-slate-100">{FILES.map(([file, text]) => (
              <li key={file} className="flex items-center justify-between gap-4 py-3 text-sm"><span>{text}</span>
                <a href={`/api/export/${file}`} download className="rounded-lg border border-slate-300 px-3.5 py-2 font-medium whitespace-nowrap hover:bg-slate-100">{file}</a></li>))}</ul>
          </>)}
      </Card>
    </>
  )
}
