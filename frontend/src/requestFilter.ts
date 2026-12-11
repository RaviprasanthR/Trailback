import type { RequestRow } from './api'

export interface Filter { q: string; status: string; flag: string; settlement: string }
export type SortKey = 'request_id' | 'booking_id' | 'customer' | 'destination' | 'requested_at' | 'status' | 'amount'
export type Dir = 'asc' | 'desc'

export function filterRows(rows: RequestRow[], f: Filter): RequestRow[] {
  const q = f.q.trim().toLowerCase()
  return rows.filter((r) =>
    (!q || [r.request_id, r.booking_id, r.customer].some((v) => v.toLowerCase().includes(q))) &&
    (!f.status || r.status === f.status) &&
    (!f.flag || r.flags.includes(f.flag)) &&
    (!f.settlement || (r.settlement_status ?? 'none') === f.settlement))
}

export function sortRows(rows: RequestRow[], key: SortKey, dir: Dir): RequestRow[] {
  const sign = dir === 'asc' ? 1 : -1
  return [...rows].sort((a, b) => {
    if (key === 'amount') {
      if (a.amount === null || b.amount === null) return (a.amount === null ? 1 : 0) - (b.amount === null ? 1 : 0)
      return sign * (Number(a.amount) - Number(b.amount))
    }
    if (key === 'requested_at') return sign * (Date.parse(a.requested_at) - Date.parse(b.requested_at))
    return sign * a[key].localeCompare(b[key], undefined, { numeric: true, sensitivity: 'base' })
  })
}
