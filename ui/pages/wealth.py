"""Pagine investimenti e PAC."""

from datetime import date
from decimal import Decimal
from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton,
    QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.bootstrap import AppContainer
from core.errors import AppError
from features.investments.models import Asset, Broker, InvestmentOperation, PacPayment, PacPlan


def _money(value: Decimal) -> str:
    return f"{value:,.2f} EUR".replace(",", "X").replace(".", ",").replace("X", ".")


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


def _selected(table: QTableWidget) -> Optional[int]:
    rows = table.selectionModel().selectedRows()
    if not rows:
        return None
    item = table.item(rows[0].row(), 0)
    value = item.data(Qt.UserRole) if item else None
    return int(value) if value is not None else None


class WealthPage(QWidget):
    """Gestione completa del patrimonio investito e dei PAC."""

    def __init__(self, container: AppContainer, on_change: Callable[[], None]) -> None:
        super().__init__()
        self.container = container
        self.on_change = on_change
        self.positions = QTableWidget()
        self.operations = QTableWidget()
        self.pac = QTableWidget()
        self.payments = QTableWidget()
        self._build()
        self.refresh()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Investimenti e PAC")
        title.setObjectName("Title")
        subtitle = QLabel("Portafoglio, PMA, plusvalenze e piani di accumulo.")
        subtitle.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        for label, handler in [
            ("Nuovo broker", self._add_broker), ("Nuovo asset", self._add_asset),
            ("Aggiorna prezzo", self._update_price), ("Registra operazione", self._add_operation),
        ]:
            button = QPushButton(label)
            if label == "Registra operazione":
                button.setObjectName("PrimaryButton")
            button.clicked.connect(handler)
            header.addWidget(button)
        header.insertLayout(0, title_box)
        header.insertStretch(1)
        layout.addLayout(header)

        tabs = QTabWidget()
        portfolio = QWidget()
        portfolio_layout = QVBoxLayout(portfolio)
        portfolio_layout.addWidget(QLabel("Posizioni correnti"))
        portfolio_layout.addWidget(self.positions)
        portfolio_layout.addWidget(QLabel("Storico operazioni"))
        portfolio_layout.addWidget(self.operations)
        tabs.addTab(portfolio, "Portafoglio")

        pac_page = QWidget()
        pac_layout = QVBoxLayout(pac_page)
        actions = QHBoxLayout()
        for label, handler in [
            ("Nuovo PAC", self._add_pac), ("Modifica PAC", self._edit_pac),
            ("Registra versamento", self._add_payment), ("Simula crescita", self._simulate),
        ]:
            button = QPushButton(label)
            button.clicked.connect(handler)
            actions.addWidget(button)
        actions.addStretch()
        pac_layout.addLayout(actions)
        pac_layout.addWidget(self.pac)
        pac_layout.addWidget(QLabel("Versamenti PAC"))
        pac_layout.addWidget(self.payments)
        tabs.addTab(pac_page, "PAC")
        layout.addWidget(tabs)

    def refresh(self) -> None:
        positions = self.container.investments.list_positions()
        _fill(
            self.positions,
            ["Broker", "Simbolo", "Asset", "Quantita", "PMA", "Prezzo", "Valore", "Risultato"],
            [
                (item.asset_id, [item.broker, item.simbolo, item.nome, str(item.quantita), _money(item.pma), _money(item.prezzo_corrente), _money(item.valore), _money(item.risultato)])
                for item in positions
            ],
        )
        brokers = {item.id: item.nome for item in self.container.investments.list_brokers()}
        assets = {item.id: item.simbolo for item in self.container.investments.list_assets()}
        operations = self.container.investments.list_operations()
        _fill(
            self.operations,
            ["Data", "Tipo", "Broker", "Asset", "Quantita", "Prezzo", "Importo", "Plus/minus"],
            [
                (item.id or 0, [item.data.isoformat(), item.tipo, brokers.get(item.broker_id, ""), assets.get(item.asset_id, ""), str(item.quantita), _money(item.prezzo), _money(item.importo), _money(item.plusvalenza)])
                for item in operations
            ],
        )
        plans = self.container.investments.list_pac()
        _fill(
            self.pac,
            ["Nome", "Broker", "Asset", "Importo", "Frequenza", "Inizio", "Rendimento", "Stato"],
            [
                (item.id or 0, [item.nome, brokers.get(item.broker_id, ""), assets.get(item.asset_id, ""), _money(item.importo_periodico), item.frequenza, item.data_inizio.isoformat(), f"{item.rendimento_atteso}%", "attivo" if item.attivo else "sospeso"])
                for item in plans
            ],
        )
        plan_names = {item.id: item.nome for item in plans}
        payments = self.container.investments.list_pac_payments()
        _fill(
            self.payments, ["Data", "PAC", "Importo", "Note"],
            [(item.id or 0, [item.data.isoformat(), plan_names.get(item.pac_id, ""), _money(item.importo), item.note]) for item in payments],
        )

    def _add_broker(self) -> None:
        name, ok = QInputDialog.getText(self, "Nuovo broker", "Nome")
        if not ok:
            return
        cash, ok = QInputDialog.getDouble(self, "Nuovo broker", "Liquidita iniziale", 0, -1_000_000_000, 1_000_000_000, 2)
        if ok:
            self._run(lambda: self.container.investments.create_broker(Broker(None, name, Decimal(str(cash)))))

    def _add_asset(self) -> None:
        symbol, ok = QInputDialog.getText(self, "Nuovo asset", "Simbolo (es. VWCE)")
        if not ok:
            return
        name, ok = QInputDialog.getText(self, "Nuovo asset", "Nome completo")
        if not ok:
            return
        kind, ok = QInputDialog.getItem(self, "Nuovo asset", "Tipo", ["ETF", "Azione", "Obbligazione", "Fondo", "Altro"], 0, False)
        if not ok:
            return
        price, ok = QInputDialog.getDouble(self, "Nuovo asset", "Prezzo corrente", 0, 0, 1_000_000_000, 4)
        if ok:
            self._run(lambda: self.container.investments.create_asset(Asset(None, symbol, name, kind, prezzo_corrente=Decimal(str(price)))))

    def _update_price(self) -> None:
        assets = self.container.investments.list_assets()
        chosen = self._choose("Aggiorna prezzo", "Asset", [(f"{a.simbolo} - {a.nome}", a.id) for a in assets])
        if chosen is None:
            return
        asset = self.container.investments.get_asset(chosen)
        price, ok = QInputDialog.getDouble(self, "Aggiorna prezzo", "Nuovo prezzo", float(asset.prezzo_corrente), 0, 1_000_000_000, 4)
        if ok:
            self._run(lambda: self.container.investments.update_asset(Asset(asset.id, asset.simbolo, asset.nome, asset.tipo, asset.valuta, Decimal(str(price)), asset.attivo)))

    def _add_operation(self) -> None:
        broker_id = self._choose("Operazione", "Broker", [(b.nome, b.id) for b in self.container.investments.list_brokers(True)])
        if broker_id is None:
            return
        asset_id = self._choose("Operazione", "Asset", [(f"{a.simbolo} - {a.nome}", a.id) for a in self.container.investments.list_assets(True)])
        if asset_id is None:
            return
        kind, ok = QInputDialog.getItem(self, "Operazione", "Tipo", ["acquisto", "vendita", "dividendo"], 0, False)
        if not ok:
            return
        if kind == "dividendo":
            amount, ok = QInputDialog.getDouble(self, "Dividendo", "Importo netto", 0, 0.01, 1_000_000_000, 2)
            operation = InvestmentOperation(None, date.today(), broker_id, asset_id, kind, Decimal("0"), Decimal("0"), importo=Decimal(str(amount)))
        else:
            quantity, ok = QInputDialog.getDouble(self, "Operazione", "Quantita", 1, 0.000001, 1_000_000_000, 6)
            if not ok:
                return
            price, ok = QInputDialog.getDouble(self, "Operazione", "Prezzo unitario", 1, 0.000001, 1_000_000_000, 6)
            if not ok:
                return
            fees, ok = QInputDialog.getDouble(self, "Operazione", "Commissioni", 0, 0, 1_000_000, 2)
            operation = InvestmentOperation(None, date.today(), broker_id, asset_id, kind, Decimal(str(quantity)), Decimal(str(price)), Decimal(str(fees)))
        if ok:
            self._run(lambda: self.container.investments.register_operation(operation))

    def _add_pac(self) -> None:
        plan = self._collect_pac(None)
        if plan:
            self._run(lambda: self.container.investments.create_pac(plan))

    def _edit_pac(self) -> None:
        pac_id = _selected(self.pac)
        if pac_id is None:
            QMessageBox.information(self, "Selezione", "Seleziona un PAC.")
            return
        plan = self._collect_pac(self.container.investments.get_pac(pac_id))
        if plan:
            self._run(lambda: self.container.investments.update_pac(plan))

    def _collect_pac(self, existing: Optional[PacPlan]) -> Optional[PacPlan]:
        name, ok = QInputDialog.getText(self, "PAC", "Nome", text=existing.nome if existing else "")
        if not ok:
            return None
        broker_id = self._choose("PAC", "Broker", [(b.nome, b.id) for b in self.container.investments.list_brokers(True)])
        asset_id = self._choose("PAC", "Asset", [(a.simbolo, a.id) for a in self.container.investments.list_assets(True)])
        if broker_id is None or asset_id is None:
            return None
        amount, ok = QInputDialog.getDouble(self, "PAC", "Importo periodico", float(existing.importo_periodico) if existing else 100, 0.01, 1_000_000_000, 2)
        if not ok:
            return None
        frequency, ok = QInputDialog.getItem(self, "PAC", "Frequenza", ["mensile", "trimestrale", "semestrale", "annuale"], 0, False)
        if not ok:
            return None
        rate, ok = QInputDialog.getDouble(self, "PAC", "Rendimento annuo atteso %", float(existing.rendimento_atteso) if existing else 5, -100, 100, 2)
        if not ok:
            return None
        return PacPlan(existing.id if existing else None, name, broker_id, asset_id, Decimal(str(amount)), frequency, existing.data_inizio if existing else date.today(), Decimal(str(rate)), existing.attivo if existing else True)

    def _add_payment(self) -> None:
        pac_id = _selected(self.pac)
        if pac_id is None:
            QMessageBox.information(self, "Selezione", "Seleziona il PAC da versare.")
            return
        plan = self.container.investments.get_pac(pac_id)
        amount, ok = QInputDialog.getDouble(self, "Versamento PAC", "Importo", float(plan.importo_periodico), 0.01, 1_000_000_000, 2)
        if ok:
            self._run(lambda: self.container.investments.register_pac_payment(PacPayment(None, pac_id, date.today(), Decimal(str(amount)))))

    def _simulate(self) -> None:
        pac_id = _selected(self.pac)
        if pac_id is None:
            QMessageBox.information(self, "Selezione", "Seleziona un PAC.")
            return
        years, ok = QInputDialog.getInt(self, "Simulazione PAC", "Anni", 10, 1, 60)
        if ok:
            projection = self.container.investments.simulate_pac(pac_id, years)
            QMessageBox.information(self, "Risultato simulazione", f"Capitale versato: {_money(projection.capitale_versato)}\nValore stimato: {_money(projection.valore_stimato)}\nRendimento stimato: {_money(projection.rendimento_stimato)}")

    def _choose(self, title: str, label: str, items: list[tuple[str, Optional[int]]]) -> Optional[int]:
        valid = [(text, value) for text, value in items if value is not None]
        if not valid:
            QMessageBox.warning(self, title, f"Nessun elemento disponibile: {label}.")
            return None
        text, ok = QInputDialog.getItem(self, title, label, [item[0] for item in valid], 0, False)
        if not ok:
            return None
        return int(next(value for name, value in valid if name == text))

    def _run(self, action: Callable[[], object]) -> None:
        try:
            action()
            self.refresh()
            self.on_change()
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))
