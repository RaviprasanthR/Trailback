import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api, FLAG_LABELS, type RequestRow } from './api'
import { rupees, when } from './format'
import { filterRows, sortRows, type Dir, type SortKey } from './requestFilter'

const COLUMNS: [SortKey | null, string][] = [
  ['request_id', 'Request'], ['booking_id', 'Booking'], ['customer', 'Customer'], ['destination', 'Destination'],
  ['requested_at', 'Requested at (IST)'], [null, 'Scope'], ['status', 'Status'], ['amount', 'Amount'],
  [null, 'Settlement'], [null, 'Flags'],
]

export default function RequestsList() {
  const [rows, setRows] = useState<RequestRow[] | null>(null)
  const [error, setError] = useState('')
  const navigate = useNavigate()
  // Filters live in the URL, so Back from a request returns to the same view.
  const [params, setParams] = useSearchParams()
  const f = { q: params.get('q') ?? '', status: params.get('status') ?? '', flag: params.get('flag') ?? '',
              settlement: params.get('settlement') ?? '' }
  const sort = (params.get('sort') ?? 'request_id') as SortKey
  const dir = (params.get('dir') ?? 'asc') as Dir

  const set = (changes: Record<string, string>) => setParams((p) => {
    for (const [k, v] of Object.entries(changes)) { if (v) p.set(k, v); else p.delete(k) }
    return p
  }, { replace: true })

  useEffect(() => {
    api<RequestRow[]>('/requests').then(setRows, (e: Error) => setError(e.message))
  }, [])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!rows) return <p className="muted">Loading requests…</p>

  const shown = sortRows(filterRows(rows, f), sort, dir)
  const filtered = Object.values(f).some(Boolean)

  return (
    <section>
      <div className="title-row">
        <h1>Cancellation requests</h1>
        <a className="button" href="/api/requests.csv" download>Export CSV</a>
      </div>

      <div className="filters">
        <input type="search" aria-label="Search requests" placeholder="Search request, booking or customer"
               value={f.q} onChange={(e) => set({ q: e.target.value })} />
        <select aria-label="Status" value={f.status} onChange={(e) => set({ status: e.target.value })}>
          <option value="">All statuses</option>
          <option value="open">open</option><option value="decided">decided</option><option value="duplicate">duplicate</option>
        </select>
        <select aria-label="Flag" value={f.flag} onChange={(e) => set({ flag: e.target.value })}>
          <option value="">All flags</option>
          {Object.entries(FLAG_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
        <select aria-label="Settlement" value={f.settlement} onChange={(e) => set({ settlement: e.target.value })}>
          <option value="">All settlements</option>
          <option value="pending">pending</option><option value="settled">settled</option><option value="none">not decided</option>
        </select>
        {filtered && <button onClick={() => set({ q: '', status: '', flag: '', settlement: '' })}>Clear filters</button>}
        <span className="muted" aria-live="polite">{shown.length} of {rows.length}</span>
      </div>

      {shown.length === 0 ? <p className="muted">No requests match.</p> : (
        <table className="grid">
          <thead>
            <tr>
              {COLUMNS.map(([key, label]) => !key ? <th key={label}>{label}</th> : (
                <th key={key} className={key === 'amount' ? 'num' : undefined}
                    aria-sort={sort === key ? (dir === 'asc' ? 'ascending' : 'descending') : 'none'}>
                  <button className="link sort"
                          onClick={() => set({ sort: key, dir: sort === key && dir === 'asc' ? 'desc' : 'asc' })}>
                    {label}{sort === key ? (dir === 'asc' ? ' ▲' : ' ▼') : ''}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => (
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
      )}
    </section>
  )
}
