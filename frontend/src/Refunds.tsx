import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from './api'
import { rupees, when } from './format'

interface Row {
  request_id: string
  customer: string
  mode: string
  amount: string
  days_since_decided: number
  expires_on: string | null
  settlement_ref: string | null
  settled_at: string | null
}
interface Tab { count: number; total: string; rows: Row[] }

const TABS = [['to_pay', 'To pay'], ['to_collect', 'To collect'], ['credit_notes', 'Credit notes'], ['settled', 'Settled']] as const
type TabName = (typeof TABS)[number][0]

export default function Refunds() {
  const [tabs, setTabs] = useState<Record<string, Tab> | null>(null)
  const [current, setCurrent] = useState<TabName>('to_pay')
  const [error, setError] = useState('')

  const load = useCallback(() => {
    Promise.all(TABS.map(([name]) => api<Tab>(`/refunds?tab=${name}`)))
      .then((all) => setTabs(Object.fromEntries(TABS.map(([name], i) => [name, all[i]]))), (e: Error) => setError(e.message))
  }, [])
  useEffect(load, [load])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!tabs) return <p className="muted">Loading refunds…</p>
  const tab = tabs[current]
  const cash = current === 'to_pay' || current === 'to_collect'

  return (
    <section>
      <div className="title-row"><h1>Refunds</h1></div>
      <div className="tabs" role="tablist">
        {TABS.map(([name, label]) => (
          <button key={name} role="tab" aria-selected={current === name} className={current === name ? 'active' : ''}
                  onClick={() => setCurrent(name)}>
            {label} <span className="muted">{tabs[name].count} · {rupees(tabs[name].total)}</span>
          </button>
        ))}
      </div>
      {tab.rows.length === 0 ? <p className="muted">Nothing here.</p> : (
        <table className="grid">
          <thead>
            <tr>
              <th>Request</th><th>Customer</th><th>Mode</th><th className="num">Amount</th>
              {current === 'credit_notes' ? <th>Expires</th> : current === 'settled' ? <th>Reference</th> : <th>Days since decided</th>}
              {cash && <th>Mark settled</th>}
            </tr>
          </thead>
          <tbody>
            {tab.rows.map((r) => (
              <tr key={r.request_id}>
                <td><Link to={`/requests/${r.request_id}`}>{r.request_id}</Link></td>
                <td>{r.customer}</td>
                <td>{r.mode.replace('_', ' ')}</td>
                <td className={`num ${Number(r.amount) < 0 ? 'negative' : ''}`}>{rupees(r.amount)}</td>
                {current === 'credit_notes' ? <td>{r.expires_on}</td>
                  : current === 'settled' ? <td>{r.settlement_ref ?? 'credit note'}{r.settled_at && <span className="muted"> · {when(r.settled_at)}</span>}</td>
                  : <td>{r.days_since_decided}</td>}
                {cash && <td><SettleForm requestId={r.request_id} onDone={load} /></td>}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}

function SettleForm({ requestId, onDone }: { requestId: string; onDone: () => void }) {
  const [ref, setRef] = useState('')
  const [error, setError] = useState('')
  async function submit(e: React.FormEvent) {
    e.preventDefault()
    try {
      await api(`/refunds/${requestId}/settle`, { method: 'POST', body: JSON.stringify({ settlement_ref: ref }) })
      onDone()
    } catch (err) {
      setError((err as Error).message)
    }
  }
  return (
    <form className="settle" onSubmit={submit}>
      <input aria-label={`Payment reference for ${requestId}`} placeholder="UTR / transaction ref" value={ref}
             onChange={(e) => setRef(e.target.value)} required />
      <button disabled={!ref.trim()}>Settled</button>
      {error && <span className="error" role="alert">{error}</span>}
    </form>
  )
}
