/** Thin fetch wrapper: JSON in and out; a failed call throws its plain `detail` message. */
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: init?.body instanceof FormData ? init.headers : { 'Content-Type': 'application/json', ...init?.headers },  // the browser sets the multipart boundary
  })
  if (!res.ok) {
    const body = await res.json().catch(() => null)
    throw new Error(body?.detail ?? `Request failed (${res.status})`)
  }
  return res.json()
}

export type Money = string

export interface RequestRow {
  request_id: string
  booking_id: string
  customer: string
  destination: string
  requested_at: string
  scope: string
  status: 'open' | 'decided' | 'duplicate'
  amount: Money | null
  settlement_status: 'pending' | 'settled' | null
  flags: string[]
}

export interface RuleRow {
  seq: number
  cutoff: number
  includes_cutoff: boolean
  label: string
  unit: 'seconds' | 'calendar_days'
  charge: 'free' | 'partial' | 'full'
}

export interface Line {
  component_id: string
  description: string
  supplier_id: string
  type: string
  status: 'already_cancelled' | 'keep' | 'past' | 'used' | 'instay' | 'cancel'
  reason: string
  sell_price_inr: Money
  lead_seconds: number | null
  lead_days: number | null
  lead_text: string | null
  version_no: number | null
  rule_seq: number | null
  rule_text: string | null
  source_quote: string | null
  charge_inr: Money | null
  working: string | null
  capped: boolean
  fx_date_used: string | null
  blocked_reason: string | null
  note: string | null
  timezone: string
  starts_at: string
  ends_at: string
  rules: RuleRow[]
  cancelled_in?: string
}

export interface Flag {
  code: string
  message: string
  component_id: string | null
}

export interface Calculation {
  request_id: string
  requested_at: string
  lines: Line[]
  totals: {
    paid: Money
    kept: Money
    cancelled_value: Money
    supplier_charges: Money
    pyt_fee: Money
    pyt_fee_working: string
    credit_note_option: Money
    refund: Money
    balance_due: Money
  }
  flags: Flag[]
  incomplete: boolean
  policy_versions: Record<string, number>
}

export interface Refund {
  request_id: string
  paid_inr: Money
  supplier_charges_inr: Money
  pyt_fee_inr: Money
  calculated_refund_inr: Money
  calculated_credit_note_inr: Money
  settlement_mode: string
  final_amount_inr: Money
  override_reason: string | null
  settlement_status: 'pending' | 'settled'
  settlement_ref: string | null
  settled_by: string | null
  settled_at: string | null
  created_at: string
}

export interface AuditEvent {
  entity: string
  entity_id: string
  action: string
  before: Record<string, unknown> | null
  after: Record<string, unknown> | null
  reason: string | null
  actor: string
  at: string
}

export interface RequestDetail {
  request: { request_id: string; booking_id: string; scope: string; requested_at: string; reason: string }
  booking: {
    booking_id: string
    customer: string
    destination: string
    travellers: number
    booking_date: string
    departure_date: string
    return_date: string
    total_value_inr: Money
    payments: { id: string; date: string; amount_inr: Money; mode: string }[]
  }
  status: RequestRow['status']
  duplicate_of: string | null
  calculation: Calculation | null
  decided: boolean
  refund: Refund | null
  flags: string[]
  reason_category: string | null
  case_note: string | null
  context: { has_insurance: boolean; non_refundable_inr: Money | null; mid_trip: boolean }
  audit: AuditEvent[]
}

export const CATEGORIES: Record<string, string> = {
  medical: 'Medical', bereavement: 'Bereavement', work: 'Work', family_event: 'Family event',
  change_of_plans: 'Change of plans', better_deal: 'Better deal', personal: 'Personal reasons',
}

export const FLAG_LABELS: Record<string, string> = {
  duplicate: 'duplicate',
  balance_due: 'balance due',
  close_to_deadline: 'close to a deadline',
  possible_genuine: 'possible genuine case',
  no_policy: 'no policy on file',
  incomplete: 'calculation incomplete',
}

export interface PolicyRow {
  seq: number
  cutoff: number
  includes_cutoff: boolean
  charge_type: 'percent' | 'fixed' | 'unknown'
  charge_percent: string | null
  fee_amount: string | null
  fee_currency: string | null
  fee_unit: 'per_item' | 'per_passenger' | null
  source_quote: string
  flag: string | null
  label?: string
  quote_found?: boolean
}

export interface PolicyDetail {
  id: number
  supplier: { supplier_id: string; name: string; service_type: string; contract_currency: string }
  version_no: number
  status: 'draft' | 'active' | 'inactive' | 'rejected'
  cutoff_unit: 'seconds' | 'calendar_days' | 'inr'
  source_text: string
  source_filename: string | null
  has_file: boolean
  reviewer_note: string | null
  created_by: string
  created_at: string
  approved_by: string | null
  approved_at: string | null
  rows: PolicyRow[]
  checks: { ok: boolean; failures: { seq: number | null; message: string }[] }
  extraction: { outcome: string; error?: string; model?: string; prompt_version?: string; attempts?: number } | null
  audit: { action: string; before: unknown; after: unknown; reason: string | null; actor: string; at: string }[]
}
