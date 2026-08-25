"""Report, export, backup e ripristino."""

from datetime import date
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.bootstrap import AppContainer
from app.settings import EXPORT_DIRECTORY
from core.errors import AppError
from features.reports.service import ReportTable


class ReportsPage(QWidget):
    def __init__(self, container: AppContainer, on_change: Callable[[], None]) -> None:
        super().__init__()
        self.container = container
        self.on_change = on_change
        self.report_type = QComboBox()
        self.table = QTableWidget()
        self.current_report: ReportTable | None = None
        self._build()
        self.refresh()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Report e sicurezza dati")
        title.setObjectName("Title")
        subtitle = QLabel("Report verificabili, export Excel/CSV e backup SQLite.")
        subtitle.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        self.report_type.addItems(["Mensile", "Movimenti", "Debiti e fidi", "Scadenze", "Investimenti", "PAC", "IVA agricola"])
        self.report_type.currentTextChanged.connect(self.refresh)
        header.addLayout(title_box)
        header.addStretch()
        header.addWidget(QLabel("Report"))
        header.addWidget(self.report_type)
        for label, handler in [
            ("Esporta CSV", self._csv), ("Esporta XLSX completo", self._xlsx),
            ("Crea backup", self._backup), ("Ripristina backup", self._restore),
        ]:
            button = QPushButton(label)
            if label == "Esporta XLSX completo":
                button.setObjectName("PrimaryButton")
            button.clicked.connect(handler)
            header.addWidget(button)
        layout.addLayout(header)
        layout.addWidget(self.table)

    def refresh(self) -> None:
        try:
            self.current_report = self._build_report(self.report_type.currentText())
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))
            return
        self._show(self.current_report)

    def _build_report(self, label: str) -> ReportTable:
        today = date.today()
        if label == "Mensile":
            return self.container.reports.monthly_summary(today.year, today.month)
        if label == "Movimenti":
            return self.container.reports.transactions_report(date(today.year, 1, 1), today)
        if label == "Debiti e fidi":
            return self.container.reports.debts_report()
        if label == "Scadenze":
            return self.container.reports.schedules_report()
        if label == "Investimenti":
            return self.container.reports.investments_report()
        if label == "PAC":
            return self.container.reports.pac_report()
        return self.container.reports.vat_report()

    def _all_reports(self) -> list[ReportTable]:
        today = date.today()
        return [
            self.container.reports.monthly_summary(today.year, today.month),
            self.container.reports.transactions_report(date(today.year, 1, 1), today),
            self.container.reports.debts_report(), self.container.reports.schedules_report(),
            self.container.reports.investments_report(), self.container.reports.pac_report(),
            self.container.reports.vat_report(),
        ]

    def _csv(self) -> None:
        if self.current_report is None:
            return
        suggested = EXPORT_DIRECTORY / f"{self.current_report.titolo.replace(' ', '_')}.csv"
        name, _ = QFileDialog.getSaveFileName(self, "Esporta CSV", str(suggested), "CSV (*.csv)")
        if name:
            self._run(lambda: self.container.reports.export_csv(self.current_report, Path(name)), "CSV esportato")

    def _xlsx(self) -> None:
        suggested = EXPORT_DIRECTORY / "Gestionale_Finanziario_Report.xlsx"
        name, _ = QFileDialog.getSaveFileName(self, "Esporta XLSX", str(suggested), "Excel (*.xlsx)")
        if name:
            self._run(lambda: self.container.reports.export_xlsx(self._all_reports(), Path(name)), "XLSX esportato")

    def _backup(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Cartella backup", str(self.container.backup_directory))
        if directory:
            self._run(lambda: self.container.backup.create_backup(Path(directory)), "Backup creato")

    def _restore(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, "Ripristina backup", str(self.container.backup_directory), "Database (*.db)")
        if not name:
            return
        answer = QMessageBox.question(self, "Conferma ripristino", "Ripristinare questo backup? Prima verra creata una copia di sicurezza del database attuale.")
        if answer != QMessageBox.Yes:
            return
        self._run(lambda: self.container.backup.restore_backup(Path(name)), "Backup ripristinato")
        self.on_change()

    def _run(self, action: Callable[[], Path], message: str) -> None:
        try:
            path = action()
            QMessageBox.information(self, message, f"Operazione completata:\n{path}")
        except (AppError, OSError) as exc:
            QMessageBox.warning(self, "Errore", str(exc))

    def _show(self, report: ReportTable) -> None:
        self.table.setColumnCount(len(report.headers))
        self.table.setHorizontalHeaderLabels(report.headers)
        self.table.setRowCount(len(report.rows))
        self.table.setCornerButtonEnabled(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        for row_index, row in enumerate(report.rows):
            for col_index, value in enumerate(row):
                item = QTableWidgetItem(str(value))
                item.setFlags(item.flags() ^ Qt.ItemIsEditable)
                self.table.setItem(row_index, col_index, item)
        self.table.resizeColumnsToContents()
