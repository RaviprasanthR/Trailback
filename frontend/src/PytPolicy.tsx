import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, type PolicyDetail } from './api'
import { rupees } from './format'
import { Versions, type Version } from './Suppliers'

/** PYT's own cancellation fee: slabs on the value cancelled (design doc B1). */
export default function PytPolicy() {
  const navigate = useNavigate()
  const [versions, setVersions] = useState<Version[] | null>(null)
  const [active, setActive] = useState<PolicyDetail | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<Version[]>('/suppliers/PYT/policies').then((vs) => {
      setVersions(vs)
      const a = vs.find((v) => v.status === 'active')
      if (a) api<PolicyDetail>(`/policies/${a.id}`).then(setActive, (e: Error) => setError(e.message))
    }, (e: Error) => setError(e.message))
  }, [])

  async function editAsNew() {
    try {
      const d = await api<PolicyDetail>(`/policies/${active!.id}/copy`, { method: 'POST' })
      navigate(`/policies/${d.id}`)
    } catch (e) { setError((e as Error).message) }
  }

  if (!versions) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Loading PYT policy…</p>
  const draft = versions.find((v) => v.status === 'draft')
  return (
    <section>
      <div className="title-row">
        <h1>PYT cancellation fee</h1>
        {draft ? <Link className="button" to={`/policies/${draft.id}`}>Review draft v{draft.version_no}</Link>
          : active && <button onClick={editAsNew}>Edit as new version</button>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {active ? (
        <div className="card panel">
          <h3>Active: v{active.version_no}</h3>
          <p className="muted">Charged on the value cancelled, band by band.</p>
          <table className="grid">
            <thead><tr><th>On the part above</th><th className="num">Fee</th></tr></thead>
            <tbody>
              {active.rows.map((r) => (
                <tr key={r.seq}><td>{rupees(String(r.cutoff))}</td><td className="num">{r.charge_percent}%</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="flag">No active PYT fee policy: requests cannot be priced.</p>}
      <h3>Versions</h3>
      <Versions supplierId="PYT" />
    </section>
  )
}
