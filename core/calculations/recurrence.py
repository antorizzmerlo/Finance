"""Calcoli per scadenze ricorrenti."""

from calendar import monthrange
from datetime import date, timedelta


def next_due_date(current: date, recurrence: str) -> date | None:
    """Restituisce la prossima data per una ricorrenza supportata."""

    if recurrence == "settimanale":
        return current + timedelta(days=7)
    if recurrence == "mensile":
        return _add_months(current, 1)
    if recurrence == "trimestrale":
        return _add_months(current, 3)
    if recurrence == "semestrale":
        return _add_months(current, 6)
    if recurrence == "annuale":
        return _add_months(current, 12)
    return None


def _add_months(value: date, months: int) -> date:
    """Somma mesi mantenendo il giorno quando possibile."""

    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, monthrange(year, month)[1])
    return date(year, month, day)
