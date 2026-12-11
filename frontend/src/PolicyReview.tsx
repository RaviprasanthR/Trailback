import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, type PolicyDetail, type PolicyRow } from './api'
import { fromInput, toInput } from './cutoff'
import { when } from './format'

/** A row as edited on screen: the cutoff in hours, days or rupees. */
type EditRow = Omit<PolicyRow, 'cutoff' | 'label' | 'quote_found'> & { cutoffInput: number }

const BLANK: EditRow = {
  seq: 0, cutoffInput: 0, includes_cutoff: true, charge_type: 'percent', charge_percent: '100',
  fee_amount: null, fee_currency: null, fee_unit: null, source_quote: '', flag: null,
}

function toEdit(p: PolicyDetail): EditRow[] {
  return p.rows.map(({ cutoff, label: _l, quote_found: _q, ...r }) => ({ ...r, cutoffInput: toInput(cutoff, p.cutoff_unit).value }))
}

/** The selected quote found in the text, whitespace-insensitive (as the server's check). */
function findQuote(text: string, quote: string): [number, number] | null {
  const words = quote.trim().split(/\s+/).filter(Boolean)
  if (!words.length) return null
  const m = new RegExp(words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+')).exec(text)
  return m ? [m.index, m.index + m[0].length] : null
}

export default function PolicyReview() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [p, setP] = useState<PolicyDetail | null>(null)
  const [rows, setRows] = useState<EditRow[]>([])
  const [unit, setUnit] = useState<PolicyDetail['cutoff_unit']>('seconds')
  const [note, setNote] = useState('')
  const [selected, setSelected] = useState(0)
  const [dirty, setDirty] = useState(false)
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const show = useCallback((d: PolicyDetail) => {
    setP(d)
    setRows(toEdit(d))
    setUnit(d.cutoff_unit)
    setNote(d.reviewer_note ?? '')
    setDirty(false)
  }, [])

  useEffect(() => {
    api<PolicyDetail>(`/policies/${id}`).then(show, (e: Error) => setError(e.message))
  }, [id, show])

  async function act(path: string, init: RequestInit, after?: (d: PolicyDetail) => void) {
    setBusy(true)
    setError('')
    try {
      const d = await api<PolicyDetail>(path, init)
      after ? after(d) : show(d)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (!p) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Loading policy…</p>
  const editable = p.status === 'draft'
  const isPyt = p.supplier.supplier_id === 'PYT'
  const failuresFor = (seq: number) => p.checks.failures.filter((f) => f.seq === seq)
  const general = p.checks.failures.filter((f) => f.seq == null)
  const suffix = toInput(0, unit).suffix

  function edit(i: number, change: Partial<EditRow>) {
    setRows((rs) => rs.map((r, j) => (j === i ? { ...r, ...change } : r)))
    setDirty(true)
  }
  function move(i: number, by: number) {
    setRows((rs) => {
      const next = [...rs]
      const [r] = next.splice(i, 1)
      next.splice(Math.max(0, Math.min(next.length, i + by)), 0, r)
      return next
    })
    setDirty(true)
  }
  const saveRows = () => act(`/policies/${p.id}/rows`, {
    method: 'PUT',
    body: JSON.stringify({
      cutoff_unit: unit,
      rows: rows.map(({ cutoffInput, ...r }) => ({ ...r, cutoff: fromInput(cutoffInput, unit) })),
    }),
  })

  const quote = rows[selected]?.source_quote ?? ''
  const hit = findQuote(p.source_text, quote)

  return (
    <section>
      <p><Link to={isPyt ? '/pyt' : '/suppliers'}>← {isPyt ? 'PYT policy' : 'Suppliers'}</Link></p>
      <div className="title-row">
        <h1>{p.supplier.name} <span className="muted">{p.supplier.supplier_id} · {p.supplier.service_type} · {p.supplier.contract_currency}</span>
          {' '}v{p.version_no} <span className={`status ${p.status}`}>{p.status}</span></h1>
        {!editable && p.status !== 'rejected' && (
          <button onClick={() => act(`/policies/${p.id}/copy`, { method: 'POST' }, (d) => navigate(`/policies/${d.id}`))}>
            Edit as new version
          </button>
        )}
      </div>
      <p className="muted">
        Source: {p.has_file ? <a href={`/api/policies/${p.id}/file`}>{p.source_filename}</a> : p.source_filename} ·
        created by {p.created_by} {when(p.created_at)}
        {p.approved_by && <> · approved by {p.approved_by} {p.approved_at && when(p.approved_at)}</>}
      </p>

      {p.extraction && (
        <p className={p.extraction.outcome === 'ok' ? 'banner' : 'flag'}>
          {p.extraction.outcome === 'ok'
            ? `Rows drafted by ${p.extraction.model} (${p.extraction.prompt_version}), cost $${p.extraction.cost_usd}. Check every row against the text.`
            : `No rows drafted. ${p.extraction.error}`}
        </p>
      )}

      <div className={`checks ${p.checks.ok ? 'ok' : 'failing'}`} role="status">
        {p.checks.ok ? '✓ All approval checks pass' : `✕ ${p.checks.failures.length} check(s) failing`}
        {dirty && <strong> · unsaved changes: save to re-run the checks</strong>}
        {general.length > 0 && <ul>{general.map((f, i) => <li key={i}>{f.message}</li>)}</ul>}
      </div>

      <div className="review">
        <div className="card source">
          <h3>Policy text</h3>
          <pre>
            {hit ? <>{p.source_text.slice(0, hit[0])}<mark>{p.source_text.slice(hit[0], hit[1])}</mark>{p.source_text.slice(hit[1])}</>
              : p.source_text}
          </pre>
        </div>

        <div className="card rows">
          <div className="title-row">
            <h3>Rows <span className="muted">({isPyt ? 'bands on the value cancelled, in rupees' : 'lead = time before the service starts'})</span></h3>
            {!isPyt && (
              <label>Cutoff unit{' '}
                <select value={unit} disabled={!editable} onChange={(e) => { setUnit(e.target.value as typeof unit); setDirty(true) }}>
                  <option value="seconds">hours</option>
                  <option value="calendar_days">calendar days</option>
                </select>
              </label>
            )}
          </div>
          <fieldset disabled={!editable} className="row-list">
            {rows.map((r, i) => {
              const fails = failuresFor(r.seq)
              return (
                <div key={i} className={`row-edit ${selected === i ? 'selected' : ''} ${fails.length ? 'failing' : ''}`}
                     onFocus={() => setSelected(i)} onClick={() => setSelected(i)}>
                  <div className="row-line">
                    <strong>#{i + 1}</strong>
                    <label>{isPyt ? 'above' : 'more than'}
                      <input type="number" min="0" step="any" value={r.cutoffInput}
                             onChange={(e) => edit(i, { cutoffInput: Number(e.target.value) })} /> {suffix}
                    </label>
                    {!isPyt && <label><input type="checkbox" checked={r.includes_cutoff}
                                             onChange={(e) => edit(i, { includes_cutoff: e.target.checked })} /> or exactly</label>}
                    <select aria-label="Charge type" value={r.charge_type}
                            onChange={(e) => edit(i, { charge_type: e.target.value as EditRow['charge_type'] })}>
                      <option value="percent">percent</option>
                      {!isPyt && <option value="fixed">fixed fee</option>}
                      <option value="unknown">unknown</option>
                    </select>
                    {r.charge_type === 'percent' && <label><input type="number" min="0" max="100" step="any" aria-label="Percent"
                      value={r.charge_percent ?? ''} onChange={(e) => edit(i, { charge_percent: e.target.value })} /> %</label>}
                    {r.charge_type === 'fixed' && <>
                      <input type="number" min="0" step="any" aria-label="Fee amount" placeholder="amount" value={r.fee_amount ?? ''}
                             onChange={(e) => edit(i, { fee_amount: e.target.value })} />
                      <input aria-label="Fee currency" placeholder="EUR" maxLength={3} size={4} value={r.fee_currency ?? ''}
                             onChange={(e) => edit(i, { fee_currency: e.target.value.toUpperCase() })} />
                      <select aria-label="Fee unit" value={r.fee_unit ?? ''}
                              onChange={(e) => edit(i, { fee_unit: (e.target.value || null) as EditRow['fee_unit'] })}>
                        <option value="">unit…</option><option value="per_item">per item</option>
                        <option value="per_passenger">per passenger</option>
                      </select>
                    </>}
                    {editable && <span className="row-tools">
                      <button type="button" aria-label="Move up" onClick={() => move(i, -1)}>↑</button>
                      <button type="button" aria-label="Move down" onClick={() => move(i, 1)}>↓</button>
                      <button type="button" aria-label="Remove row" onClick={() => { setRows(rows.filter((_, j) => j !== i)); setDirty(true) }}>✕</button>
                    </span>}
                  </div>
                  <textarea rows={2} aria-label="Quote from the policy text" placeholder="Quote, word for word" value={r.source_quote}
                            onChange={(e) => edit(i, { source_quote: e.target.value })} />
                  <input className="flag-input" aria-label="Flag" placeholder="Flag (any doubt, in plain words)" value={r.flag ?? ''}
                         onChange={(e) => edit(i, { flag: e.target.value || null })} />
                  {!dirty && p.rows[i]?.label && <div className="muted">Reads as: {p.rows[i].label}</div>}
                  {fails.map((f, k) => <div key={k} className="error">{f.message}</div>)}
                </div>
              )
            })}
          </fieldset>
          {editable && (
            <div className="row-actions">
              <button type="button" onClick={() => { setRows([...rows, { ...BLANK, seq: rows.length + 1 }]); setDirty(true) }}>+ Add row</button>
              <button type="button" className="primary" disabled={busy || !dirty} onClick={saveRows}>Save rows</button>
            </div>
          )}
        </div>
      </div>

      <div className="card review-footer">
        <label>Reviewer note (needed when any row has a flag)
          <textarea rows={2} value={note} disabled={!editable} onChange={(e) => setNote(e.target.value)}
                    onBlur={() => editable && note !== (p.reviewer_note ?? '') &&
                      act(`/policies/${p.id}`, { method: 'PATCH', body: JSON.stringify({ reviewer_note: note }) },
                        (d) => { setP(d); setNote(d.reviewer_note ?? '') })} />  {/* keeps unsaved row edits */}
        </label>
        {editable && note !== (p.reviewer_note ?? '') && (
          <div><button type="button" disabled={busy}
                       onClick={() => act(`/policies/${p.id}`, { method: 'PATCH', body: JSON.stringify({ reviewer_note: note }) },
                                          (d) => { setP(d); setNote(d.reviewer_note ?? '') })}>Save note</button></div>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        {editable && (
          <div className="row-actions">
            {rejecting ? <>
              <input aria-label="Reason for rejecting" placeholder="Reason for rejecting" value={reason} onChange={(e) => setReason(e.target.value)} />
              <button disabled={busy || !reason.trim()} onClick={() => act(`/policies/${p.id}/reject`, { method: 'POST', body: JSON.stringify({ reason }) })}>
                Confirm reject</button>
              <button onClick={() => setRejecting(false)}>Cancel</button>
            </> : <button onClick={() => setRejecting(true)}>Reject</button>}
            <button className="primary" disabled={busy || dirty || !p.checks.ok}
                    title={dirty ? 'Save the rows first' : p.checks.ok ? '' : 'Every check must pass'}
                    onClick={() => act(`/policies/${p.id}/approve`, { method: 'POST' })}>Approve</button>
          </div>
        )}
      </div>
    </section>
  )
}
