export type CutoffUnit = 'seconds' | 'calendar_days' | 'inr'

const SUFFIX: Record<CutoffUnit, string> = { seconds: 'h', calendar_days: 'days', inr: '₹' }

/** Stored cutoff → what the reviewer types: seconds are entered as hours. */
export function toInput(cutoff: number, unit: CutoffUnit): { value: number; suffix: string } {
  return { value: unit === 'seconds' ? cutoff / 3600 : cutoff, suffix: SUFFIX[unit] }
}

export function fromInput(value: number, unit: CutoffUnit): number {
  return unit === 'seconds' ? Math.round(value * 3600) : Math.round(value)
}
