import { describe, expect, it } from 'vitest'
import { lead, rupees } from './format'

describe('rupees', () => {
  it('groups the Indian way', () => {
    expect(rupees('234550')).toBe('₹2,34,550')
    expect(rupees('755783')).toBe('₹7,55,783')
    expect(rupees('999')).toBe('₹999')
  })
  it('shows negatives with a minus sign before the symbol', () => {
    expect(rupees('-690')).toBe('−₹690')
  })
  it('shows whole rupees only', () => {
    expect(rupees('54884.22')).toBe('₹54,884')
  })
  it('passes a missing amount through as a dash', () => {
    expect(rupees(null)).toBe('—')
  })
})

describe('lead', () => {
  it('shows days, hours and minutes', () => {
    expect(lead(2 * 86400 + 3 * 3600 + 5 * 60)).toBe('2d 3h 5m')
    expect(lead(23 * 3600)).toBe('23h 0m')
  })
  it('says when the item had already started', () => {
    expect(lead(-60)).toBe('already started')
  })
})
