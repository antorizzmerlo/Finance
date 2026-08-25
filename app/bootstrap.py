"""Bootstrap dell'app: database, repository, servizi e backup giornaliero."""

from datetime import date

from app.settings import DATABASE_PATH, MIGRATIONS_PATH
from data.backup import BackupService
from data.database import Database
from data.repositories.finance_repository import FinanceRepository
from data.repositories.investment_repository import InvestmentRepository
from features.dashboard.service import DashboardService
from features.planning.service import PlanningService
from features.reports.service import ReportService


class AppContainer:
    """Contenitore semplice delle dipendenze principali."""

    def __init__(self, database_path=DATABASE_PATH) -> None:
        self.database_path = database_path
        self.database = Database(database_path, MIGRATIONS_PATH)
        self.database.apply_migrations()
        self.connection = self.database.connect()
        self.repository = FinanceRepository(self.connection)
        self.repository.seed_default_categories()
        self.investments = InvestmentRepository(self.connection)
        self.planning = PlanningService(self.connection, self.repository)
        self.reports = ReportService(self.repository, self.investments, self.planning)
        self.backup = BackupService(self.connection, database_path)
        self.dashboard_service = DashboardService(self.repository)
        self.backup_directory = database_path.parent / "backup"
        self._automatic_backup()

    def _automatic_backup(self) -> None:
        """Crea al massimo un backup al giorno se l'opzione e attiva."""

        row = self.connection.execute(
            "SELECT valore FROM app_settings WHERE chiave='backup_automatico'"
        ).fetchone()
        if row is not None and row["valore"] != "1":
            return
        self.backup_directory.mkdir(parents=True, exist_ok=True)
        prefix = f"gestionale_backup_{date.today():%Y%m%d}_"
        if any(item.name.startswith(prefix) for item in self.backup_directory.glob("*.db")):
            return
        self.backup.create_backup(self.backup_directory)

    def close(self) -> None:
        """Chiude la connessione al database."""

        self.connection.close()
