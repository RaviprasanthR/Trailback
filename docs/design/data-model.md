# Data model

The tables in `backend/app/models.py`.

```mermaid
erDiagram
    bookings ||--o{ components : contains
    bookings ||--o{ payments : "paid by"
    bookings ||--o{ cancellation_requests : receives
    cities ||--o{ components : "located in"
    suppliers ||--o{ components : supplies
    suppliers ||--o{ supplier_policies : has
    supplier_policies ||--o{ policy_rules : "made of"
    supplier_policies |o--o{ components : "booked under"
    cancellation_requests ||--o| refunds : "decided as"
    cancellation_requests ||--o| credit_notes : "issued as"

    bookings {
        string booking_id PK
        string customer
        string destination
        int travellers
        date booking_date
        date departure_date
        date return_date
        decimal total_value_inr
    }
    cities {
        string name PK
        string timezone
    }
    suppliers {
        string supplier_id PK
        string name
        string service_type
        string contract_currency
    }
    supplier_policies {
        int id PK
        string supplier_id FK
        int version_no
        string status "draft, active, inactive, rejected"
        string cutoff_unit "seconds, calendar_days, inr"
        string source_filename
        text source_text
        text reviewer_note
        string created_by
        string approved_by
        timestamptz approved_at
        timestamptz created_at
    }
    policy_rules {
        int id PK
        int policy_id FK
        int seq
        bigint cutoff
        bool includes_cutoff
        string charge_type "percent, fixed, unknown"
        decimal charge_percent
        decimal fee_amount
        string fee_currency
        string fee_unit "per_item, per_passenger"
        text source_quote
        text flag
    }
    components {
        string component_id PK
        string booking_id FK
        string supplier_id FK
        string city FK
        int policy_id FK
        bool is_active
        string type
        string description
        date service_date
        time service_time_local
        int nights
        decimal supplier_cost
        string supplier_currency
        decimal sell_price_inr
        timestamptz starts_at
        timestamptz ends_at
    }
    payments {
        string id PK
        string booking_id FK
        date payment_date
        decimal amount_inr
        string mode
    }
    fx_rates {
        date date PK
        string currency PK
        decimal inr_per_unit
    }
    cancellation_requests {
        string request_id PK
        string booking_id FK
        timestamptz requested_at
        string scope "ALL or item ids"
        text reason
        string status "open, decided, duplicate"
    }
    refunds {
        string request_id PK, FK
        string booking_id FK
        decimal paid_inr
        decimal supplier_charges_inr
        decimal pyt_fee_inr
        decimal calculated_refund_inr
        decimal calculated_credit_note_inr
        string settlement_mode
        decimal final_amount_inr
        text override_reason
        jsonb breakdown
        string settlement_status "pending, settled"
        string settlement_ref
        string settled_by
        timestamptz settled_at
        timestamptz created_at
    }
    credit_notes {
        string id PK
        string request_id FK
        string booking_id FK
        string customer
        decimal amount_inr
        date expires_on
        timestamptz created_at
    }
    audit_events {
        int id PK
        string entity
        string entity_id
        string action
        jsonb before
        jsonb after
        text reason
        string actor
        timestamptz at
    }
```
