import { describe, expect, it } from 'vitest'
import { fromInput, toInput } from './cutoff'

describe('cutoff input', () => {
  it('shows seconds as hours', () => {
    expect(toInput(86400, 'seconds')).toEqual({ value: 24, suffix: 'h' })
    expect(toInput(5400, 'seconds')).toEqual({ value: 1.5, suffix: 'h' })
  })
  it('keeps calendar days and rupees as they are', () => {
    expect(toInput(10, 'calendar_days')).toEqual({ value: 10, suffix: 'days' })
    expect(toInput(200000, 'inr')).toEqual({ value: 200000, suffix: '₹' })
  })
  it('stores hours as whole seconds', () => {
    expect(fromInput(24, 'seconds')).toBe(86400)
    expect(fromInput(1.5, 'seconds')).toBe(5400)
    expect(fromInput(7, 'calendar_days')).toBe(7)
  })
})
