import { useCallback, useEffect, useState } from 'react'
import { get, post } from './api'
import { Button } from './ui'
import Dashboard from './pages/Dashboard'
import Issues from './pages/Issues'
import Customers from './pages/Customers'
import CustomerCard from './pages/CustomerCard'
import Duplicates from './pages/Duplicates'
import Journal from './pages/Journal'
import Export from './pages/Export'

const NAV = [['', 'Overview'], ['issues', 'Issues'], ['customers', 'Customers'], ['duplicates', 'Duplicates'], ['journal', 'Journal'], ['export', 'Export']]
const PAGES = { '': Dashboard, issues: Issues, customers: Customers, duplicates: Duplicates, journal: Journal, export: Export }

const readRoute = () => {
  const parts = window.location.hash.replace(/^#\/?/, '').split('/')
  return parts.map((p) => { try { return decodeURIComponent(p) } catch { return p } })
}

export default function App() {
  const [route, setRoute] = useState(readRoute)
  const [summary, setSummary] = useState(null)
  const [version, setVersion] = useState(0)
  const [busy, setBusy] = useState('')
  const [notice, setNotice] = useState(null)

  useEffect(() => {
    const onHash = () => { setRoute(readRoute()); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  useEffect(() => { get('/summary').then(setSummary, (e) => setNotice({ error: true, text: e.message })) }, [version])

  /** Run an action, show its result or error, then refresh every view. */
  const run = useCallback(async (label, action, done) => {
    setBusy(label); setNotice(null)
    try {
      const result = await action()
      const text = typeof done === 'function' ? done(result) : done
      if (text) setNotice({ text })
      return result
    } catch (e) {
      setNotice({ error: true, text: e.message })
    } finally {
      setBusy(''); setVersion((v) => v + 1)
    }
  }, [])

  const confirmReplace = () => !summary?.has_data || window.confirm('This replaces all current data. Continue?')
  const loadDemo = () => confirmReplace() && run('Loading demo data…', () => post('/demo'),
    (r) => `Demo data loaded: ${r.customers} customers, ${r.invoices} invoices.`)
  const reset = () => window.confirm('Delete all data, messages and the journal?') &&
    run('Resetting…', () => post('/reset'), 'All data was deleted.').then(() => { window.location.hash = '' })

  const ctx = { summary, version, run, busy, loadDemo, confirmReplace }
  const Page = PAGES[route[0]] ?? Dashboard
  const badge = { duplicates: summary?.duplicates_pending, customers: summary?.cases?.awaiting_approval }

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-4 py-3">
          <a href="#/" className="text-lg font-semibold">Invoice<span className="text-brand-dark">Ready</span></a>
          <nav className="order-last flex w-full gap-1 overflow-x-auto lg:order-none lg:w-auto lg:flex-1" aria-label="Main">
            {NAV.map(([key, label]) => {
              const active = route[0] === key || (key === 'customers' && route[0] === 'customer')
              return (
                <a key={key} href={`#/${key}`} aria-current={active ? 'page' : undefined}
                  className={`rounded-lg px-3 py-1.5 text-sm whitespace-nowrap ${active ? 'bg-blue-50 font-medium text-brand-dark' : 'text-slate-600 hover:bg-slate-100'}`}>
                  {label}{badge[key] > 0 && <span className="ml-1.5 rounded-full bg-amber-100 px-1.5 text-xs text-amber-900">{badge[key]}</span>}
                </a>
              )
            })}
          </nav>
          <div className="ml-auto flex gap-2">
            <Button onClick={loadDemo} disabled={!!busy}>Load demo data</Button>
            <Button kind="danger" onClick={reset} disabled={!!busy || !summary?.has_data}>Reset</Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">
        <div aria-live="polite">
          {busy && <p className="mb-4 rounded-lg bg-blue-50 px-4 py-2.5 text-sm text-blue-900">{busy}</p>}
          {!busy && notice && (
            <p className={`mb-4 flex justify-between gap-4 rounded-lg px-4 py-2.5 text-sm ${notice.error ? 'bg-red-50 text-red-800' : 'bg-green-50 text-green-900'}`}>
              {notice.text}<button aria-label="Dismiss" onClick={() => setNotice(null)}>✕</button>
            </p>
          )}
        </div>
        {route[0] === 'customer' ? <CustomerCard key={route[1]} id={route[1]} {...ctx} /> : <Page {...ctx} />}
      </main>
      <footer className="mx-auto max-w-6xl px-4 pb-8 text-xs text-slate-500">
        Prototype. Checks are a simplified subset, not a full PINT AE validation. No real messages are sent.
        {summary && (summary.llm.available ? ` Local LLM: ${summary.llm.model}.` : ' Local LLM is off: templates are used.')}
      </footer>
    </div>
  )
}
