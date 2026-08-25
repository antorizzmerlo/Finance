"""Calcoli e persistenza dei piani finanziari previsionali."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import sqlite3

from core.calculations.debts import calculate_amortized_payment
from core.errors import NotFoundError, ValidationError
from data.repositories.finance_repository import FinanceRepository


CENT = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _add_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    month_days = [31, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28,
                  31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return date(year, month, min(value.day, month_days[month - 1]))


@dataclass(frozen=True)
class Installment:
    numero: int
    data_scadenza: date
    quota_capitale: Decimal
    quota_interessi: Decimal
    importo: Decimal
    capitale_residuo: Decimal


@dataclass(frozen=True)
class RepaymentScenario:
    rata_mensile: Decimal
    risparmio_extra: Decimal
    mesi: int
    interessi_totali: Decimal
    data_fine: date


@dataclass(frozen=True)
class CreditLineProjection:
    giorni: int
    interessi: Decimal
    costo_percentuale_limite: Decimal
    residuo_disponibile: Decimal


class PlanningService:
    """Genera piani riproducibili e salva gli eventi finanziari principali."""

    def __init__(self, conn: sqlite3.Connection, repository: FinanceRepository) -> None:
        self.conn = conn
        self.repository = repository

    def build_amortization_plan(self, debt_id: int) -> list[Installment]:
        debt = self.repository.get_debt(debt_id)
        if debt.tipo_debito == "fido":
            raise ValidationError("Un fido non usa un piano di ammortamento a rate.")
        duration = debt.durata_mesi
        if not duration or duration <= 0:
            if debt.rata <= 0:
                raise ValidationError("Servono durata o rata per generare il piano.")
            duration = max(1, int((debt.capitale_residuo / debt.rata).to_integral_value(rounding="ROUND_CEILING")))
        payment = debt.rata
        if debt.modalita_rata == "automatica":
            payment = calculate_amortized_payment(debt.capitale_residuo, debt.tasso_annuo, duration)

        monthly_rate = debt.tasso_annuo / Decimal("100") / Decimal("12")
        residual = debt.capitale_residuo
        plan: list[Installment] = []
        due = debt.prossima_scadenza or _add_months(debt.data_inizio, 1)
        for number in range(1, duration + 1):
            interest = _money(residual * monthly_rate)
            capital = min(residual, max(Decimal("0"), payment - interest))
            if number == duration or capital >= residual:
                capital = residual
            total = _money(capital + interest)
            residual = _money(max(Decimal("0"), residual - capital))
            plan.append(Installment(number, due, _money(capital), interest, total, residual))
            due = _add_months(due, 1)
            if residual == 0:
                break
        return plan

    def save_amortization_plan(self, debt_id: int) -> int:
        plan = self.build_amortization_plan(debt_id)
        with self.conn:
            self.conn.execute(
                "DELETE FROM debt_installments WHERE debt_id=? AND stato='prevista'",
                (debt_id,),
            )
            for item in plan:
                self.conn.execute(
                    """
                    INSERT OR REPLACE INTO debt_installments(
                        debt_id, numero, data_scadenza, quota_capitale, quota_interessi,
                        importo, capitale_residuo, stato
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'prevista')
                    """,
                    (
                        debt_id, item.numero, item.data_scadenza.isoformat(),
                        str(item.quota_capitale), str(item.quota_interessi),
                        str(item.importo), str(item.capitale_residuo),
                    ),
                )
        return len(plan)

    def simulate_early_repayment(
        self, debt_id: int, extra_monthly: Decimal, today: date | None = None
    ) -> RepaymentScenario:
        debt = self.repository.get_debt(debt_id)
        if extra_monthly < 0:
            raise ValidationError("Il risparmio extra non puo essere negativo.")
        payment = debt.rata + extra_monthly
        if payment <= 0:
            raise ValidationError("La rata complessiva deve essere positiva.")
        monthly_rate = debt.tasso_annuo / Decimal("100") / Decimal("12")
        residual = debt.capitale_residuo
        total_interest = Decimal("0")
        months = 0
        while residual > 0 and months < 1200:
            interest = _money(residual * monthly_rate)
            capital = payment - interest
            if capital <= 0:
                raise ValidationError("La rata non copre gli interessi: il debito non si riduce.")
            residual = _money(max(Decimal("0"), residual - capital))
            total_interest += interest
            months += 1
        if residual > 0:
            raise ValidationError("Il piano supera cento anni e non e sostenibile.")
        start = today or date.today()
        return RepaymentScenario(
            rata_mensile=_money(debt.rata),
            risparmio_extra=_money(extra_monthly),
            mesi=months,
            interessi_totali=_money(total_interest),
            data_fine=_add_months(start, months),
        )

    def project_credit_line(self, debt_id: int, days: int) -> CreditLineProjection:
        debt = self.repository.get_debt(debt_id)
        if debt.tipo_debito != "fido":
            raise ValidationError("Il record selezionato non e un fido.")
        if days <= 0 or days > 3660:
            raise ValidationError("I giorni devono essere compresi tra 1 e 3660.")
        interest = _money(
            debt.capitale_residuo * debt.tasso_annuo / Decimal("100")
            * Decimal(days) / Decimal("365")
        )
        limit = debt.limite_fido or Decimal("0")
        residual = max(Decimal("0"), limit - debt.capitale_residuo)
        cost_percentage = Decimal("0") if limit <= 0 else _money(interest / limit * Decimal("100"))
        return CreditLineProjection(days, interest, cost_percentage, _money(residual))

    def register_credit_interest_estimate(
        self, debt_id: int, start: date, end: date
    ) -> int:
        if end < start:
            raise ValidationError("La data finale precede quella iniziale.")
        debt = self.repository.get_debt(debt_id)
        if debt.tipo_debito != "fido":
            raise ValidationError("Il record selezionato non e un fido.")
        days = (end - start).days + 1
        projection = self.project_credit_line(debt_id, days)
        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO credit_line_interest_events(
                    debt_id, data_inizio, data_fine, giorni, importo_usato,
                    tasso_annuo, interessi, stato
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'stimato')
                """,
                (
                    debt_id, start.isoformat(), end.isoformat(), days,
                    str(debt.capitale_residuo), str(debt.tasso_annuo),
                    str(projection.interessi),
                ),
            )
        return int(cursor.lastrowid)

    def list_interest_events(self, debt_id: int | None = None) -> list[sqlite3.Row]:
        sql = "SELECT e.*, d.nome AS debito_nome FROM credit_line_interest_events e JOIN debts d ON d.id=e.debt_id"
        params: tuple[object, ...] = ()
        if debt_id is not None:
            sql += " WHERE e.debt_id=?"
            params = (debt_id,)
        return self.conn.execute(sql + " ORDER BY e.data_fine DESC, e.id DESC", params).fetchall()

    def list_installments(self, debt_id: int) -> list[sqlite3.Row]:
        if self.repository.get_debt(debt_id).id is None:
            raise NotFoundError(f"Debito non trovato: {debt_id}")
        return self.conn.execute(
            "SELECT * FROM debt_installments WHERE debt_id=? ORDER BY numero", (debt_id,)
        ).fetchall()
