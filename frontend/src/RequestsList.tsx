import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, FLAG_LABELS, type RequestRow } from './api'
import { rupees, when } from './format'

export default function RequestsList() {
  const [rows, setRows] = useState<RequestRow[] | null>(null)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  useEffect(() => {
    api<RequestRow[]>('/requests').then(setRows, (e: Error) => setError(e.message))
  }, [])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!rows) return <p className="muted">Loading requests…</p>

  return (
    <section>
      <div className="title-row">
        <h1>Cancellation requests</h1>
        <a className="button" href="/api/requests.csv" download>Export CSV</a>
      </div>
      <table className="grid">
        <thead>
          <tr>
            <th>Request</th><th>Booking</th><th>Customer</th><th>Destination</th><th>Requested at (IST)</th>
            <th>Scope</th><th>Status</th><th className="num">Amount</th><th>Settlement</th><th>Flags</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.request_id} className="clickable" tabIndex={0}
                onClick={() => navigate(`/requests/${r.request_id}`)}
                onKeyDown={(e) => e.key === 'Enter' && navigate(`/requests/${r.request_id}`)}>
              <td><strong>{r.request_id}</strong></td>
              <td>{r.booking_id}</td>
              <td>{r.customer}</td>
              <td>{r.destination}</td>
              <td>{when(r.requested_at)}</td>
              <td className="scope">{r.scope}</td>
              <td><span className={`status ${r.status}`}>{r.status}</span></td>
              <td className={`num ${Number(r.amount) < 0 ? 'negative' : ''}`}>{rupees(r.amount)}</td>
              <td>{r.settlement_status ?? '—'}</td>
              <td>{r.flags.map((f) => <span key={f} className={`chip ${f}`}>{FLAG_LABELS[f] ?? f}</span>)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
