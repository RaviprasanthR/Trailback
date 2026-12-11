const grouped = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })

/** API money string → "₹2,34,550" / "−₹690"; whole rupees (exact values live in the working text). */
export function rupees(amount: string | null | undefined): string {
  if (amount == null) return '—'
  const n = Math.round(Number(amount))
  return (n < 0 ? '−₹' : '₹') + grouped.format(Math.abs(n))
}

/** Seconds before the start → "2d 3h 5m". */
export function lead(seconds: number): string {
  if (seconds < 0) return 'already started'
  const d = Math.floor(seconds / 86400)
  const h = Math.floor((seconds % 86400) / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  return d ? `${d}d ${h}h ${m}m` : `${h}h ${m}m`
}

/** ISO time → "11 Dec 2026, 14:30" in the given zone. */
export function when(iso: string, timeZone = 'Asia/Kolkata'): string {
  return new Date(iso).toLocaleString('en-GB', {
    timeZone, day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}
