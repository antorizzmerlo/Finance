"""Servizio applicativo per alimentare la dashboard."""

from datetime import date

from core.calculations.forecast import build_dashboard_snapshot, build_vat_summary
from core.models import DashboardSnapshot, VatSummary
from data.repositories.finance_repository import FinanceRepository


class DashboardService:
    """Coordina repository e calcoli previsionali."""

    def __init__(self, repository: FinanceRepository) -> None:
        self.repository = repository

    def get_snapshot(self, today: date | None = None, scope: str = "dashboard") -> DashboardSnapshot:
        """Restituisce i KPI calcolati alla data corrente."""

        reference_date = today or date.today()
        return build_dashboard_snapshot(
            accounts=self.repository.list_accounts(),
            debts=self.repository.list_debts(),
            schedules=self.repository.list_schedule_items(stato="aperta"),
            today=reference_date,
            scope=scope,
        )

    def get_vat_summary(self, scope: str = "agricolo") -> VatSummary:
        """Restituisce il riepilogo IVA operativo."""

        return build_vat_summary(
            transactions=self.repository.list_transactions(limit=10_000),
            schedules=self.repository.list_schedule_items(stato="aperta"),
            scope=scope,
        )
