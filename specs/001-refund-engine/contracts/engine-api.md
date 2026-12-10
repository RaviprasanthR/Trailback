# Contract: engine public API

Exported from `engine/__init__.py`. Types are in [data-model.md](../data-model.md). Nothing else is public.

```python
def service_window(service_date: date, service_time: time | None, nights: int | None,
                   item_type: str, timezone: str) -> tuple[datetime, datetime]:
    """(starts_at, ends_at), timezone-aware. Visa and insurance use Asia/Kolkata."""

def price_request(request: Request, booking: Booking, pyt_policy: Policy,
                  fx: Mapping[tuple[date, str], Decimal]) -> Result:
    """Pure. Same inputs, same Result."""

def check_policy(policy: Policy, source_text: str, contract_currency: str | None,
                 fx_currencies: set[str]) -> CheckResult:
    """Approval checks (FR-016..FR-018). contract_currency is None for PYT."""
```

Guarantees:
- No I/O, no global state, no network, web or database imports.
- `price_request` never raises for a blocked item; it reports it in the line and sets `incomplete`.
- Invalid input types raise `TypeError`/`ValueError` (a caller bug, not a business case).
