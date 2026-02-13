from datetime import datetime, date

def business_days_between(start_dt: datetime | None, end_date: date) -> int:
    if not start_dt:
        return 0
    start_date = start_dt.date()
    if end_date <= start_date:
        return 0

    days = 0
    d = start_date
    while d < end_date:
        d = d.fromordinal(d.toordinal() + 1)
        if d.weekday() < 5:  # Mon–Fri
            days += 1
    return days

FINAL_STATUSES = {"Approved", "Rejected"}

def refresh_wir_sla(wir, now_dt: datetime | None = None) -> None:
    """Update elapsed_days (business days) and auto-close after >5 days inactivity.
    Respects final statuses (Approved/Rejected) and already-closed records.
    """
    now_dt = now_dt or datetime.utcnow()

    # If already closed, do nothing (keep as-is)
    if getattr(wir, "is_closed", False):
        return

    # If final, do not auto-close into "Closed"
    if (getattr(wir, "status", None) or "").strip() in FINAL_STATUSES:
        wir.elapsed_days = 0
        return

    # Initialize last_action_at if missing
    if not getattr(wir, "last_action_at", None):
        wir.last_action_at = getattr(wir, "submission_timestamp", None) or now_dt
        wir.elapsed_days = 0
        return

    wir.elapsed_days = int(business_days_between(wir.last_action_at, now_dt.date()))

    if wir.elapsed_days > 5:
        wir.is_closed = True
        wir.closed_at = now_dt
        wir.status = "Closed"

def reset_wir_sla(wir, now_dt: datetime | None = None) -> None:
    now_dt = now_dt or datetime.utcnow()
    wir.last_action_at = now_dt
    wir.elapsed_days = 0
    wir.is_closed = False
    wir.closed_at = None