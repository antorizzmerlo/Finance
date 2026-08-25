"""Calcoli per debiti, mutui e fidi.

Le formule stanno nel core, non nella UI. In questo modo la stessa logica potra
essere usata da finestre, report, test automatici ed export.
"""

from decimal import Decimal, ROUND_HALF_UP


MONTHS_PER_YEAR = Decimal("12")
CENT = Decimal("0.01")


def round_money(value: Decimal) -> Decimal:
    """Arrotonda un importo ai centesimi."""

    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_amortized_payment(
    principal: Decimal,
    annual_rate_percent: Decimal,
    duration_months: int,
) -> Decimal:
    """Calcola la rata costante mensile con ammortamento alla francese.

    Formula:
        rata = P * i / (1 - (1 + i)^-n)

    dove P e il capitale, i e il tasso mensile e n il numero di mesi.
    Se il tasso e zero, la rata diventa capitale / mesi.
    """

    if principal <= 0:
        return Decimal("0")
    if duration_months <= 0:
        return Decimal("0")

    monthly_rate = annual_rate_percent / Decimal("100") / MONTHS_PER_YEAR
    if monthly_rate == 0:
        return round_money(principal / Decimal(duration_months))

    factor = (Decimal("1") + monthly_rate) ** Decimal(-duration_months)
    payment = principal * monthly_rate / (Decimal("1") - factor)
    return round_money(payment)


def estimate_credit_line_interest(
    used_amount: Decimal,
    annual_rate_percent: Decimal,
    months: int = 1,
) -> Decimal:
    """Stima gli interessi di un fido per un numero intero di mesi."""

    if used_amount <= 0 or annual_rate_percent <= 0 or months <= 0:
        return Decimal("0")

    interest = used_amount * annual_rate_percent / Decimal("100") * Decimal(months) / MONTHS_PER_YEAR
    return round_money(interest)
