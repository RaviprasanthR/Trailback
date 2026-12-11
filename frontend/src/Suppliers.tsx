import { Fragment, useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, type PolicyDetail } from './api'
import { when } from './format'

interface Ref { id: number; version_no: number }
interface SupplierRow {
  supplier_id: string; name: string; service_type: string; contract_currency: string
  active: Ref | null; draft: Ref | null
}
export interface Version {
  id: number; version_no: number; status: PolicyDetail['status']; source_filename: string | null
  created_by: string; created_at: string; approved_by: string | null; approved_at: string | null
  reviewer_note: string | null; cost_usd: string | null
}

const TYPES = ['hotel', 'activity', 'transfer', 'flight', 'visa', 'insurance']

export default function Suppliers() {
  const [data, setData] = useState<{ drafts_waiting: number; rows: SupplierRow[] } | null>(null)
  const [q, setQ] = useState('')
  const [type, setType] = useState('')
  const [drafts, setDrafts] = useState(false)
  const [open, setOpen] = useState<string | null>(null)
  const [panel, setPanel] = useState<'add' | string | null>(null)  // 'add' or a supplier id for a new version
  const [error, setError] = useState('')

  const load = useCallback(() => {
    const params = new URLSearchParams({ q, type, ...(drafts ? { drafts: 'true' } : {}) })
    api<typeof data>(`/suppliers?${params}`).then(setData, (e: Error) => setError(e.message))
  }, [q, type, drafts])
  useEffect(load, [load])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data) return <p className="muted">Loading suppliers…</p>

  return (
    <section>
      <div className="title-row">
        <h1>Suppliers</h1>
        <button onClick={() => setPanel(panel === 'add' ? null : 'add')}>Add supplier</button>
      </div>
      {panel === 'add' && <AddSupplier onDone={(id) => { setPanel(id); load() }} onCancel={() => setPanel(null)} />}
      {panel && panel !== 'add' && <NewVersion supplierId={panel} onCancel={() => setPanel(null)} />}

      <div className="filters">
        <button className={drafts ? 'active' : ''} aria-pressed={drafts} onClick={() => setDrafts(!drafts)}>
          Drafts waiting for review: {data.drafts_waiting}
        </button>
        <select aria-label="Service type" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">All types</option>
          {TYPES.map((t) => <option key={t}>{t}</option>)}
        </select>
        <input type="search" aria-label="Search suppliers" placeholder="Search name or id" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>

      {data.rows.length === 0 ? <p className="muted">No suppliers match.</p> : (
        <table className="grid">
          <thead><tr><th>Supplier</th><th>Type</th><th>Currency</th><th>Active</th><th>Draft</th><th /></tr></thead>
          <tbody>
            {data.rows.map((s) => (
              <Fragment key={s.supplier_id}>
                <tr>
                  <td>
                    <button className="link" aria-expanded={open === s.supplier_id}
                            onClick={() => setOpen(open === s.supplier_id ? null : s.supplier_id)}>
                      {open === s.supplier_id ? '▾' : '▸'} {s.name}
                    </button> <span className="muted">{s.supplier_id}</span>
                  </td>
                  <td>{s.service_type}</td>
                  <td>{s.contract_currency}</td>
                  <td>{s.active ? `v${s.active.version_no}` : <span className="flag">no policy</span>}</td>
                  <td>{s.draft && <span className="status draft">v{s.draft.version_no}</span>}</td>
                  <td>{s.draft ? <Link className="button" to={`/policies/${s.draft.id}`}>Review draft</Link>
                    : <button onClick={() => { setPanel(s.supplier_id); window.scrollTo(0, 0) }}>New version</button>}</td>
                </tr>
                {open === s.supplier_id && <tr><td colSpan={6}><Versions supplierId={s.supplier_id} /></td></tr>}
              </Fragment>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}

export function Versions({ supplierId }: { supplierId: string }) {
  const [rows, setRows] = useState<Version[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { api<Version[]>(`/suppliers/${supplierId}/policies`).then(setRows, (e: Error) => setError(e.message)) }, [supplierId])
  if (error) return <p className="error">{error}</p>
  if (!rows) return <p className="muted">Loading versions…</p>
  if (!rows.length) return <p className="muted">No versions yet.</p>
  return (
    <table className="grid versions">
      <thead><tr><th>Version</th><th>Status</th><th>Source</th><th>Created</th><th>Approved</th><th>Note</th><th>LLM cost</th><th /></tr></thead>
      <tbody>
        {rows.map((v) => (
          <tr key={v.id}>
            <td>v{v.version_no}</td>
            <td><span className={`status ${v.status}`}>{v.status}</span></td>
            <td>{v.source_filename}</td>
            <td>{v.created_by} <span className="muted">{when(v.created_at)}</span></td>
            <td>{v.approved_by && <>{v.approved_by} <span className="muted">{v.approved_at && when(v.approved_at)}</span></>}</td>
            <td>{v.reviewer_note}</td>
            <td>{v.cost_usd ? `$${v.cost_usd}` : '—'}</td>
            <td><Link to={`/policies/${v.id}`}>{v.status === 'draft' ? 'Review' : 'View'}</Link></td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function AddSupplier({ onDone, onCancel }: { onDone: (id: string) => void; onCancel: () => void }) {
  const [f, setF] = useState({ supplier_id: '', name: '', service_type: 'hotel', contract_currency: '' })
  const [error, setError] = useState('')
  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    try {
      const s = await api<{ supplier_id: string }>('/suppliers', { method: 'POST', body: JSON.stringify(f) })
      onDone(s.supplier_id)
    } catch (err) { setError((err as Error).message) }
  }
  const field = (k: keyof typeof f) => ({ value: f[k], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value }) })
  return (
    <form className="card panel" onSubmit={submit}>
      <h3>Add supplier</h3>
      <label>Supplier id <input required placeholder="SUP-500" {...field('supplier_id')} /></label>
      <label>Name <input required {...field('name')} /></label>
      <label>Service type <select {...field('service_type')}>{TYPES.map((t) => <option key={t}>{t}</option>)}</select></label>
      <label>Contract currency <input required maxLength={3} size={4} placeholder="EUR" {...field('contract_currency')} /></label>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row-actions"><button type="button" onClick={onCancel}>Cancel</button><button className="primary">Add, then add its policy</button></div>
    </form>
  )
}

/** Upload or paste a policy; the server reads it, drafts rows (when an LLM is set up) and checks them. */
export function NewVersion({ supplierId, onCancel }: { supplierId: string; onCancel: () => void }) {
  const navigate = useNavigate()
  const [file, setFile] = useState<File | null>(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(e: React.FormEvent) {
    e.preventDefault()
    const body = new FormData()
    if (file) body.append('file', file)
    else body.append('text', text)
    setBusy(true)
    setError('')
    try {
      const d = await api<PolicyDetail>(`/suppliers/${supplierId}/policies`, { method: 'POST', body })
      navigate(`/policies/${d.id}`)
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }
  return (
    <form className="card panel" onSubmit={submit}>
      <h3>New policy version for {supplierId}</h3>
      <label>Policy file (PDF, DOCX, TXT or MD, up to 2 MB)
        <input type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      </label>
      <label>or paste the policy text
        <textarea rows={6} value={text} disabled={!!file} onChange={(e) => setText(e.target.value)} />
      </label>
      {busy && <p className="muted" role="status">Reading the text, drafting rows and running the checks… this can take up to a minute.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row-actions">
        <button type="button" onClick={onCancel} disabled={busy}>Cancel</button>
        <button className="primary" disabled={busy || (!file && !text.trim())}>Extract rules</button>
      </div>
    </form>
  )
}
