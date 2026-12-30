import { useCallback, useEffect, useState } from 'react'
import { get } from './api'

export const FIELD = {
  name_en: 'Name (EN)', name_ar: 'Name (AR)', trn: 'TRN', tin: 'TIN', country_code: 'Country code',
  emirate: 'Emirate', city: 'City', address: 'Address', email: 'Email', invoice_number: 'Invoice number',
  issue_date: 'Issue date', currency: 'Currency', subtotal: 'Subtotal', vat: 'VAT', total: 'Total',
}

const STATUS = {
  found: ['Found', '•', 'bg-slate-100 text-slate-700'],
  message_drafted: ['Message drafted', '✎', 'bg-sky-50 text-sky-800'],
  waiting_reply: ['Waiting for reply', '…', 'bg-sky-50 text-sky-800'],
  reply_received: ['Reply received', '↩', 'bg-sky-50 text-sky-800'],
  awaiting_approval: ['Awaiting approval', '!', 'bg-amber-100 text-amber-900'],
  needs_human: ['Needs human', '▲', 'bg-red-50 text-red-800'],
  fixed: ['Fixed', '✓', 'bg-green-50 text-green-800'],
  ready: ['Ready', '✓', 'bg-green-50 text-green-800'],
  merged: ['Merged', '⇄', 'bg-slate-100 text-slate-600'],
}
export const STATUS_ORDER = ['found', 'message_drafted', 'waiting_reply', 'reply_received', 'awaiting_approval', 'fixed', 'needs_human']

export function Status({ value }) {
  const [label, icon, color] = STATUS[value] ?? [value, '•', 'bg-slate-100 text-slate-700']
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${color}`}>
      <span aria-hidden="true">{icon}</span>{label}
    </span>
  )
}

export function Button({ kind = 'secondary', className = '', ...props }) {
  const color = {
    primary: 'bg-brand-dark text-white hover:bg-blue-900',
    secondary: 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-100',
    danger: 'border border-red-300 bg-white text-red-700 hover:bg-red-50',
  }[kind]
  return <button type="button" className={`rounded-lg px-3.5 py-2 text-sm font-medium transition disabled:opacity-50 ${color} ${className}`} {...props} />
}

export function Card({ title, extra, children, className = '' }) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white p-5 ${className}`}>
      {(title || extra) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">{title}</h2>{extra}
        </div>
      )}
      {children}
    </section>
  )
}

export const Empty = ({ children }) => <p className="py-8 text-center text-sm text-slate-500">{children}</p>
export const PageTitle = ({ title, children }) => (
  <div className="mb-5"><h1 className="text-xl font-semibold">{title}</h1>
    {children && <p className="mt-1 max-w-3xl text-sm text-slate-600">{children}</p>}</div>
)

export function Table({ head, children }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead><tr className="border-b border-slate-200 text-xs text-slate-500">
          {head.map((h, i) => <th key={i} className="py-2 pr-4 font-medium whitespace-nowrap">{h}</th>)}
        </tr></thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
      </table>
    </div>
  )
}
export const Td = ({ className = '', ...p }) => <td className={`py-2.5 pr-4 align-top ${className}`} {...p} />

export const Value = ({ children }) =>
  children ? <span className="break-words">{children}</span> : <span className="text-slate-500 italic">empty</span>

export const time = (iso) => (iso ? new Date(iso).toLocaleString('en-GB', { dateStyle: 'short', timeStyle: 'medium' }) : '')

/** Load data and reload it whenever `version` changes. */
export function useData(path, version) {
  const [state, setState] = useState({ data: null, error: null })
  const load = useCallback(() => {
    let live = true
    get(path).then((data) => live && setState({ data, error: null }), (e) => live && setState({ data: null, error: e.message }))
    return () => { live = false }
  }, [path])
  useEffect(load, [load, version])
  return state
}

export function Loaded({ state, children }) {
  if (state.error) return <Empty>{state.error}</Empty>
  if (!state.data) return <Empty>Loading…</Empty>
  return children(state.data)
}
