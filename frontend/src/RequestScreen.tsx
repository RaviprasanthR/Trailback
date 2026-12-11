import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, CATEGORIES, FLAG_LABELS, type Calculation, type Line, type RequestDetail } from './api'
import { lead, rupees, when } from './format'

const STATUS_TEXT: Record<Line['status'], string> = {
  cancel: 'cancel', keep: 'kept', past: 'already happened', used: 'used', instay: 'in stay',
  already_cancelled: 'already cancelled',
}

export default function RequestScreen() {
  const { id } = useParams()
  const [data, setData] = useState<RequestDetail | null>(null)
  const [error, setError] = useState('')
  const load = useCallback(() => {
    api<RequestDetail>(`/requests/${id}`).then(setData, (e: Error) => setError(e.message))
  }, [id])

  useEffect(() => {
    setData(null)
    setError('')
    load()
  }, [load])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data) return <p className="muted">Loading {id}…</p>
  const calc = data.calculation

  return (
    <section>
      <p><Link to="/">← Requests</Link></p>
      <div className="title-row">
        <h1>{data.request.request_id} <span className={`status ${data.status}`}>{data.status}</span></h1>
        <div>{data.flags.map((f) => <span key={f} className={`chip ${f}`}>{FLAG_LABELS[f] ?? f}</span>)}</div>
      </div>
      <Header data={data} />

      {data.status === 'duplicate' && (
        <p className="banner">
          Duplicate of <Link to={`/requests/${data.duplicate_of}`}>{data.duplicate_of}</Link>: same booking and
          items. Nothing to calculate or decide here.
        </p>
      )}

      {calc && (
        <>
          {data.decided && <p className="banner">Decided: showing the calculation stored at the decision.</p>}
          {calc.flags.length > 0 && (
            <ul className="flags">
              {calc.flags.map((f, i) => <li key={i} className={`flag ${f.code}`}>{f.message}</li>)}
            </ul>
          )}
          <h2>Timeline</h2>
          <Timeline calc={calc} />
          <h2>Items</h2>
          <Items calc={calc} />
          <div className="side-by-side">
            <div>
              <h2>Money</h2>
              <MoneyPanel data={data} calc={calc} />
              {(data.status === 'open' || data.refund?.settlement_status === 'pending') && (
                <>
                  <h2>{data.status === 'open' ? 'Decide' : 'Change the pending refund'}</h2>
                  <DecisionForm key={data.refund?.final_amount_inr ?? 'open'} data={data} calc={calc} onSaved={load} />
                </>
              )}
            </div>
            <div>
              <h2>Genuine case</h2>
              <GenuineCase data={data} onSaved={setData} />
            </div>
          </div>
        </>
      )}

      <h2>Audit trail</h2>
      <Audit data={data} />
    </section>
  )
}

function Header({ data }: { data: RequestDetail }) {
  const b = data.booking
  return (
    <div className="cards">
      <div className="card">
        <h3>Booking {b.booking_id}</h3>
        <dl>
          <dt>Customer</dt><dd>{b.customer}</dd>
          <dt>Destination</dt><dd>{b.destination}</dd>
          <dt>Travellers</dt><dd>{b.travellers}</dd>
          <dt>Trip</dt><dd>{b.departure_date} → {b.return_date}</dd>
          <dt>Booked</dt><dd>{b.booking_date}</dd>
          <dt>Total value</dt><dd>{rupees(b.total_value_inr)}</dd>
        </dl>
      </div>
      <div className="card">
        <h3>Payments</h3>
        <table className="plain">
          <tbody>
            {b.payments.map((p) => (
              <tr key={p.id}><td>{p.date}</td><td>{p.mode}</td><td className="num">{rupees(p.amount_inr)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="card">
        <h3>Request</h3>
        <dl>
          <dt>Requested</dt><dd>{when(data.request.requested_at)} IST</dd>
          <dt>Scope</dt><dd className="scope">{data.request.scope}</dd>
        </dl>
        <blockquote>{data.request.reason}</blockquote>
      </div>
    </div>
  )
}

/** One bar per item, on its own scale: policy rows as coloured bands, the request moment as a line. */
function Timeline({ calc }: { calc: Calculation }) {
  const req = Date.parse(calc.requested_at)
  return (
    <div className="timeline" role="list">
      <div className="legend">
        <span className="band free">free</span><span className="band partial">partial charge</span>
        <span className="band full">full charge</span><span className="band kept">kept</span>
        <span className="band used">used / in stay</span><span className="band gone">already cancelled</span>
        <span><i className="marker-key" /> request</span>
      </div>
      {calc.lines.map((l) => <TimelineRow key={l.component_id} line={l} req={req} />)}
    </div>
  )
}

function TimelineRow({ line, req }: { line: Line; req: number }) {
  const start = Date.parse(line.starts_at)
  const label = <div className="tl-label" title={line.description}>{line.description}</div>
  if (line.status !== 'cancel' || line.rules.length === 0) {
    const kind = { keep: 'kept', past: 'kept', used: 'used', instay: 'used', already_cancelled: 'gone', cancel: 'full' }[line.status]
    return (
      <div className="tl-row" role="listitem">
        {label}
        <div className="tl-bar"><div className={`band ${kind}`} style={{ left: 0, width: '100%' }}>
          {line.rules.length === 0 && line.status === 'cancel' ? 'no policy on file' : STATUS_TEXT[line.status]}
        </div></div>
        <div className="tl-lead muted">{when(line.starts_at, line.timezone)}</div>
      </div>
    )
  }
  // cutoffs as moments before the start; calendar days drawn as whole days (approximate, the table is exact)
  const rules = [...line.rules].sort((a, b) => a.seq - b.seq)
  const at = (cutoff: number, unit: string) => start - cutoff * (unit === 'calendar_days' ? 86400 : 1) * 1000
  const finite = rules.filter((r) => r.cutoff > 0).map((r) => at(r.cutoff, r.unit))
  const lo = Math.min(req, ...finite) - 0.15 * Math.max(start - Math.min(req, ...finite), 3600e3)
  const hi = Math.max(start, req) + 0.05 * (start - lo)
  const x = (t: number) => `${((t - lo) / (hi - lo)) * 100}%`
  return (
    <div className="tl-row" role="listitem">
      {label}
      <div className="tl-bar">
        {rules.map((r, i) => {
          const from = i === 0 ? lo : at(rules[i - 1].cutoff, rules[i - 1].unit)
          const to = at(r.cutoff, r.unit)
          return <div key={r.seq} className={`band ${r.charge} ${r.seq === line.rule_seq ? 'applied' : ''}`}
                      style={{ left: x(from), width: `calc(${x(to)} - ${x(from)})` }} title={r.label} />
        })}
        <div className="tl-start" style={{ left: x(start) }} title={`starts ${when(line.starts_at, line.timezone)}`} />
        <div className="tl-marker" style={{ left: x(req) }} title="request" />
      </div>
      <div className="tl-lead">{line.lead_seconds != null ? lead(line.lead_seconds) : ''}</div>
    </div>
  )
}

function Items({ calc }: { calc: Calculation }) {
  return (
    <table className="grid items">
      <thead>
        <tr>
          <th>Item</th><th>Status</th><th>Start (local / IST)</th><th>Lead</th><th>Policy row and quote</th>
          <th className="num">Price</th><th className="num">Charge</th><th>Working</th>
        </tr>
      </thead>
      <tbody>
        {calc.lines.map((l) => (
          <tr key={l.component_id} className={l.blocked_reason ? 'blocked' : ''}>
            <td><strong>{l.description}</strong><div className="muted">{l.component_id} · {l.supplier_id}</div></td>
            <td><span className={`status ${l.status}`}>{STATUS_TEXT[l.status]}</span>
              <div className="muted">{l.reason}</div></td>
            <td>{when(l.starts_at, l.timezone)} <span className="muted">{l.timezone}</span>
              <div className="muted">{when(l.starts_at)} IST</div></td>
            <td>{l.lead_seconds != null ? lead(l.lead_seconds) : '—'}
              {l.lead_days != null && <div className="muted">{l.lead_days} calendar day(s)</div>}</td>
            <td>
              {l.rule_text && <div>v{l.version_no} {l.rule_text}</div>}
              {l.source_quote && <q className="quote">{l.source_quote}</q>}
              {l.note && <div className="note">{l.note}</div>}
              {l.blocked_reason && <div className="error">Blocked: {l.blocked_reason}</div>}
            </td>
            <td className="num">{rupees(l.sell_price_inr)}</td>
            <td className="num">{l.status === 'cancel' ? rupees(l.charge_inr) : '—'}</td>
            <td className="working">{l.working ?? ''}{l.fx_date_used && <div className="muted">FX date {l.fx_date_used}</div>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function MoneyPanel({ data, calc }: { data: RequestDetail; calc: Calculation }) {
  const t = calc.totals
  const payments = data.booking.payments.reduce((s, p) => s + Number(p.amount_inr), 0)
  const earlier = payments - Number(t.paid)
  const row = (label: string, value: string, cls = '', sub?: string) => (
    <tr className={cls}><th>{label}{sub && <div className="muted working">{sub}</div>}</th>
      <td className="num">{rupees(value)}</td></tr>
  )
  return (
    <div className="cards">
      <div className="card money">
        {calc.incomplete && <p className="error" role="alert">Calculation incomplete: blocked items have no charge.</p>}
        <table className="plain">
          <tbody>
            {earlier > 0 && row('Payments', String(payments))}
            {earlier > 0 && row('Less earlier refunds', String(-earlier))}
            {row('Paid', t.paid)}
            {row('Kept (used or not cancelled)', String(-Number(t.kept)))}
            {row('Supplier charges', String(-Number(t.supplier_charges)))}
            {row('Credit note option (PYT fee waived)', t.credit_note_option, 'sub')}
            {row('PYT fee', String(-Number(t.pyt_fee)), '', t.pyt_fee_working)}
            {row('Refund', t.refund, `total ${Number(t.refund) < 0 ? 'negative' : ''}`)}
            {Number(t.balance_due) > 0 && row('Balance due from customer', t.balance_due, 'negative')}
          </tbody>
        </table>
      </div>
      {data.refund && (
        <div className="card">
          <h3>Decision</h3>
          <dl>
            <dt>Settlement</dt><dd>{data.refund.settlement_mode.replace('_', ' ')}</dd>
            <dt>Final amount</dt><dd>{rupees(data.refund.final_amount_inr)}</dd>
            {data.refund.override_reason && <><dt>Reason</dt><dd>{data.refund.override_reason}</dd></>}
            <dt>Status</dt><dd>{data.refund.settlement_status}
              {data.refund.settlement_ref && ` (ref ${data.refund.settlement_ref})`}</dd>
          </dl>
        </div>
      )}
    </div>
  )
}

const MODES = [
  ['credit_note', 'Credit note (PYT fee waived)'], ['bank_transfer', 'Bank transfer'], ['upi', 'UPI'],
  ['card_reversal', 'Card reversal'],
] as const

/** Decide an open request, or change a pending refund (same rules; the server has the final word). */
function DecisionForm({ data, calc, onSaved }: { data: RequestDetail; calc: Calculation; onSaved: () => void }) {
  const t = calc.totals
  const calculatedFor = (m: string) => (m === 'credit_note' ? t.credit_note_option : t.refund)
  const refund = data.refund
  const [mode, setMode] = useState(refund?.settlement_mode ?? 'bank_transfer')
  const [final, setFinal] = useState(refund ? String(Number(refund.final_amount_inr)) : t.refund)
  const [reason, setReason] = useState(refund?.override_reason ?? '')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const calculated = calculatedFor(mode)
  const needsReason = calc.incomplete || Number(final) !== Number(calculated)
  const creditNoteBlocked = mode === 'credit_note' && Number(final) <= 0

  function pickMode(m: string) {
    setMode(m)
    if (!refund) setFinal(calculatedFor(m))  // prefill by mode while deciding
  }

  async function save(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError('')
    const body = JSON.stringify({ settlement_mode: mode, final_amount_inr: final, override_reason: needsReason ? reason : null })
    try {
      if (refund) await api(`/refunds/${data.request.request_id}`, { method: 'PATCH', body })
      else await api(`/requests/${data.request.request_id}/decide`, { method: 'POST', body })
      onSaved()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="card decide" onSubmit={save}>
      <fieldset>
        <legend>Settlement</legend>
        {MODES.map(([value, label]) => (
          <label key={value} className="radio">
            <input type="radio" name="mode" value={value} checked={mode === value} onChange={() => pickMode(value)} />
            {label} <span className="muted">calculated {rupees(calculatedFor(value))}</span>
          </label>
        ))}
      </fieldset>
      <label>
        Final amount (₹, negative = customer owes)
        <input type="number" step="0.01" required value={final} onChange={(e) => setFinal(e.target.value)} />
      </label>
      {needsReason && (
        <label>
          Reason <strong>(required: {calc.incomplete ? 'calculation incomplete' : 'amount changed'})</strong>
          <textarea rows={2} required value={reason} onChange={(e) => setReason(e.target.value)}
                    placeholder="e.g. Patong waived the hotel charge after call, ref 4471" />
        </label>
      )}
      {creditNoteBlocked && <p className="error">A credit note needs a final amount above zero.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary" disabled={saving || creditNoteBlocked || (needsReason && !reason.trim())}>
        {saving ? 'Saving…' : refund ? 'Save change' : `Decide: ${rupees(final)} by ${mode.replace('_', ' ')}`}
      </button>
    </form>
  )
}

/** The tool never decides goodwill: it shows the category and context; the agent changes the amount with a reason. */
function GenuineCase({ data, onSaved }: { data: RequestDetail; onSaved: (d: RequestDetail) => void }) {
  const [error, setError] = useState('')
  const [note, setNote] = useState(data.case_note ?? '')
  const c = data.context
  const open = data.status === 'open'
  async function patch(what: 'category' | 'note', body: object) {
    setError('')
    try {
      const d = await api<RequestDetail>(`/requests/${data.request.request_id}/${what}`,
        { method: 'PATCH', body: JSON.stringify(body) })
      onSaved(d)
      setNote(d.case_note ?? '')
    } catch (err) {
      setError((err as Error).message)
    }
  }
  return (
    <div className="card genuine">
      <dl>
        <dt><label htmlFor="category">Reason category</label></dt>
        <dd>
          <select id="category" value={data.reason_category ?? ''} onChange={(e) => patch('category', { reason_category: e.target.value })}
                  disabled={!open}>
            {Object.entries(CATEGORIES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </dd>
        <dt>Travel insurance</dt><dd>{c.has_insurance ? 'yes, on this booking' : 'no'}</dd>
        <dt>Non-refundable</dt><dd>{rupees(c.non_refundable_inr)}</dd>
        <dt>Mid-trip</dt><dd>{c.mid_trip ? 'yes, the trip had started' : 'no'}</dd>
      </dl>
      <label className="case-note">
        Note <span className="muted">(optional)</span>
        <textarea rows={3} maxLength={2000} value={note} disabled={!open} onChange={(e) => setNote(e.target.value)}
                  placeholder="Anything else about this case, e.g. what the customer told you on the call" />
      </label>
      {open && <button type="button" disabled={note.trim() === (data.case_note ?? '')}
                       onClick={() => patch('note', { note })}>Save note</button>}
      {error && <p className="error" role="alert">{error}</p>}
      <p className="muted">Goodwill is your call: change the final amount with a reason.</p>
    </div>
  )
}

function Audit({ data }: { data: RequestDetail }) {
  if (data.audit.length === 0) return <p className="muted">No events yet.</p>
  return (
    <table className="grid">
      <thead><tr><th>When (IST)</th><th>Who</th><th>What</th><th>Change</th><th>Reason</th></tr></thead>
      <tbody>
        {data.audit.map((e, i) => (
          <tr key={i}>
            <td>{when(e.at)}</td><td>{e.actor}</td><td>{e.entity} {e.entity_id}: {e.action.replace(/_/g, ' ')}</td>
            <td>{describe(e.before)} → {describe(e.after)}</td><td>{e.reason ?? ''}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function describe(v: Record<string, unknown> | null) {
  return v ? Object.entries(v).map(([k, x]) => `${k.replace(/_/g, ' ')}: ${x}`).join(', ') : '—'
}
