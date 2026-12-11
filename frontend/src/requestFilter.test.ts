import { describe, expect, it } from 'vitest'
import type { RequestRow } from './api'
import { filterRows, sortRows } from './requestFilter'

const row = (o: Partial<RequestRow>): RequestRow => ({
  request_id: 'CR-1', booking_id: 'BK-1', customer: 'Asha Rao', destination: 'Bali',
  requested_at: '2026-01-01T10:00:00+05:30', scope: 'full', status: 'open', amount: '100',
  settlement_status: null, flags: [], ...o,
})

const rows = [
  row({ request_id: 'CR-9002', booking_id: 'BK-7', customer: 'Asha Rao', amount: '-690', flags: ['balance_due'] }),
  row({ request_id: 'CR-9010', booking_id: 'BK-3', customer: 'Vikram Shah', status: 'decided', settlement_status: 'pending', amount: '5000' }),
  row({ request_id: 'CR-9005', booking_id: 'BK-3', customer: 'vikram shah', status: 'duplicate', amount: null, flags: ['duplicate'] }),
]
const ids = (rs: RequestRow[]) => rs.map((r) => r.request_id)
const all = { q: '', status: '', flag: '', settlement: '' }

describe('filterRows', () => {
  it('searches request, booking and customer, ignoring case', () => {
    expect(ids(filterRows(rows, { ...all, q: 'VIKRAM' }))).toEqual(['CR-9010', 'CR-9005'])
    expect(ids(filterRows(rows, { ...all, q: 'bk-7' }))).toEqual(['CR-9002'])
    expect(ids(filterRows(rows, { ...all, q: '9005' }))).toEqual(['CR-9005'])
  })
  it('filters by status, flag and settlement together', () => {
    expect(ids(filterRows(rows, { ...all, status: 'open' }))).toEqual(['CR-9002'])
    expect(ids(filterRows(rows, { ...all, flag: 'duplicate' }))).toEqual(['CR-9005'])
    expect(ids(filterRows(rows, { ...all, settlement: 'pending' }))).toEqual(['CR-9010'])
    expect(ids(filterRows(rows, { ...all, settlement: 'none' }))).toEqual(['CR-9002', 'CR-9005'])
    expect(ids(filterRows(rows, { ...all, q: 'vikram', status: 'open' }))).toEqual([])
  })
})

describe('sortRows', () => {
  it('sorts amounts as numbers, with no amount last either way', () => {
    expect(ids(sortRows(rows, 'amount', 'asc'))).toEqual(['CR-9002', 'CR-9010', 'CR-9005'])
    expect(ids(sortRows(rows, 'amount', 'desc'))).toEqual(['CR-9010', 'CR-9002', 'CR-9005'])
  })
  it('sorts text with numbers in order and does not change the input', () => {
    expect(ids(sortRows(rows, 'request_id', 'desc'))).toEqual(['CR-9010', 'CR-9005', 'CR-9002'])
    expect(ids(rows)).toEqual(['CR-9002', 'CR-9010', 'CR-9005'])
  })
})
