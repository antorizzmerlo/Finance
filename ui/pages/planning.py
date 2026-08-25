"""Pagina piani debito, rientro anticipato e fidi."""

from decimal import Decimal
from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.bootstrap import AppContainer
from core.errors import AppError


def _money(value: Decimal) -> str:
    return f"{value:,.2f} EUR".replace(",", "X").replace(".", ",").replace("X", ".")


class PlanningPage(QWidget):
    def __init__(self, container: AppContainer, on_change: Callable[[], None]) -> None:
        super().__init__()
        self.container = container
        self.on_change = on_change
        self.debts = QTableWidget()
        self.details = QTableWidget()
        self._build()
        self.refresh()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Piani debiti e fidi")
        title.setObjectName("Title")
        subtitle = QLabel("Rate, interessi, rientro anticipato e costo delle linee di credito.")
        subtitle.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()
        for label, handler in [
            ("Genera piano rate", self._generate),
            ("Simula risparmio", self._simulate),
            ("Proietta fido", self._credit_projection),
        ]:
            button = QPushButton(label)
            if label == "Genera piano rate":
                button.setObjectName("PrimaryButton")
            button.clicked.connect(handler)
            header.addWidget(button)
        layout.addLayout(header)
        layout.addWidget(self.debts)
        layout.addWidget(QLabel("Dettaglio piano / eventi interessi"))
        layout.addWidget(self.details)

    def refresh(self) -> None:
        debts = self.container.repository.list_debts(only_active=False)
        self._fill(
            self.debts,
            ["Tipo", "Nome", "Creditore", "Residuo/Usato", "Tasso", "Rata/Interessi", "Stato"],
            [(item.id or 0, [item.tipo_debito, item.nome, item.creditore, _money(item.capitale_residuo), f"{item.tasso_annuo}%", _money(item.rata), item.stato]) for item in debts],
        )
        self.details.setRowCount(0)

    def _generate(self) -> None:
        debt_id = self._selected()
        if debt_id is None:
            return
        try:
            count = self.container.planning.save_amortization_plan(debt_id)
            rows = self.container.planning.list_installments(debt_id)
            self._fill(
                self.details,
                ["N.", "Scadenza", "Quota capitale", "Quota interessi", "Rata", "Residuo"],
                [(int(row["id"]), [str(row["numero"]), row["data_scadenza"], _money(Decimal(str(row["quota_capitale"]))), _money(Decimal(str(row["quota_interessi"]))), _money(Decimal(str(row["importo"]))), _money(Decimal(str(row["capitale_residuo"])))]) for row in rows],
            )
            QMessageBox.information(self, "Piano generato", f"Create {count} rate previste.")
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))

    def _simulate(self) -> None:
        debt_id = self._selected()
        if debt_id is None:
            return
        extra, ok = QInputDialog.getDouble(self, "Rientro anticipato", "Risparmio extra mensile", 100, 0, 1_000_000_000, 2)
        if not ok:
            return
        try:
            scenario = self.container.planning.simulate_early_repayment(debt_id, Decimal(str(extra)))
            base = self.container.planning.simulate_early_repayment(debt_id, Decimal("0"))
            saved_months = base.mesi - scenario.mesi
            saved_interest = base.interessi_totali - scenario.interessi_totali
            QMessageBox.information(
                self, "Confronto piano",
                f"Piano attuale: {base.mesi} mesi, interessi {_money(base.interessi_totali)}\n"
                f"Con risparmio: {scenario.mesi} mesi, interessi {_money(scenario.interessi_totali)}\n\n"
                f"Risparmio: {saved_months} mesi e {_money(saved_interest)} di interessi.\n"
                f"Fine prevista: {scenario.data_fine.isoformat()}",
            )
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))

    def _credit_projection(self) -> None:
        debt_id = self._selected()
        if debt_id is None:
            return
        days, ok = QInputDialog.getInt(self, "Proiezione fido", "Giorni", 30, 1, 3660)
        if not ok:
            return
        try:
            result = self.container.planning.project_credit_line(debt_id, days)
            QMessageBox.information(
                self, "Costo fido",
                f"Interessi stimati: {_money(result.interessi)}\n"
                f"Fido residuo: {_money(result.residuo_disponibile)}\n"
                f"Costo sul limite: {result.costo_percentuale_limite}%",
            )
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))

    def _selected(self) -> Optional[int]:
        rows = self.debts.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(self, "Selezione", "Seleziona prima un debito o un fido.")
            return None
        item = self.debts.item(rows[0].row(), 0)
        return int(item.data(Qt.UserRole)) if item else None

    @staticmethod
    def _fill(table: QTableWidget, headers: list[str], rows: list[tuple[int, list[str]]]) -> None:
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setRowCount(len(rows))
        table.setCornerButtonEnabled(False)
        table.verticalHeader().setVisible(False)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        for row_index, (record_id, values) in enumerate(rows):
            for col_index, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() ^ Qt.ItemIsEditable)
                if col_index == 0:
                    item.setData(Qt.UserRole, record_id)
                table.setItem(row_index, col_index, item)
        table.resizeColumnsToContents()
