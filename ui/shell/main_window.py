"""Finestra principale della v3."""

from datetime import date
from decimal import Decimal
from typing import Callable, Optional

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QCheckBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.bootstrap import AppContainer
from core.errors import AppError
from core.calculations.debts import calculate_amortized_payment, estimate_credit_line_interest
from core.calculations.forecast import build_liquidity_curve
from core.models import Account, Category, Debt, MonthlyBudget, ScheduleItem, Transaction
from ui.charts.liquidity_chart import LiquidityChart
from ui.charts.bar_chart import BarChart
from ui.components.metric_card import MetricCard
from ui.pages.planning import PlanningPage
from ui.pages.reports import ReportsPage
from ui.pages.wealth import WealthPage


def format_money(value: Decimal) -> str:
    """Formatta un importo in euro in modo leggibile."""

    return f"{value:,.2f} EUR".replace(",", "X").replace(".", ",").replace("X", ".")


def selected_record_id(table: QTableWidget) -> Optional[int]:
    """Legge l'id nascosto dalla riga selezionata."""

    selected_rows = table.selectionModel().selectedRows()
    if not selected_rows:
        return None

    first_item = table.item(selected_rows[0].row(), 0)
    if first_item is None:
        return None

    record_id = first_item.data(Qt.UserRole)
    return int(record_id) if record_id is not None else None


def due_status_label(due_date: date, today: date | None = None) -> str:
    """Restituisce una label operativa per una scadenza."""

    reference = today or date.today()
    days = (due_date - reference).days
    if days < 0:
        return f"scaduta da {abs(days)} g"
    if days == 0:
        return "oggi"
    if days == 1:
        return "domani"
    return f"tra {days} g"


class MainWindow(QMainWindow):
    """Shell principale: sidebar, pagine e azioni rapide."""

    def __init__(self, container: AppContainer) -> None:
        super().__init__()
        self.container = container
        self.setWindowTitle("Gestionale Finanziario v3")
        self.resize(1280, 820)

        self.stack = QStackedWidget()
        self.dashboard_page = DashboardPage(container)
        self.analysis_page = AnalysisPage(container)
        self.budgets_page = BudgetsPage(container, self._refresh_pages)
        self.transactions_page = TransactionsPage(container, self._refresh_pages)
        self.categories_page = CategoriesPage(container, self._refresh_pages)
        self.accounts_page = AccountsPage(container)
        self.debts_page = DebtsPage(container)
        self.schedules_page = SchedulesPage(container)
        self.planning_page = PlanningPage(container, self._refresh_pages)
        self.wealth_page = WealthPage(container, self._refresh_pages)
        self.reports_page = ReportsPage(container, self._refresh_pages)

        for page in [
            self.dashboard_page,
            self.analysis_page,
            self.budgets_page,
            self.transactions_page,
            self.categories_page,
            self.accounts_page,
            self.debts_page,
            self.schedules_page,
            self.planning_page,
            self.wealth_page,
            self.reports_page,
        ]:
            self.stack.addWidget(page)

        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)

    def _build_sidebar(self) -> QFrame:
        """Crea la navigazione laterale."""

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(240)

        title = QLabel("Finanze v3")
        title.setObjectName("Title")
        subtitle = QLabel("Piano debiti e liquidita")
        subtitle.setObjectName("Subtitle")

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(18, 24, 18, 18)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(16)

        nav_items: list[tuple[str, int]] = [
            ("Dashboard", 0),
            ("Analisi", 1),
            ("Budget", 2),
            ("Movimenti", 3),
            ("Categorie", 4),
            ("Conti", 5),
            ("Debiti", 6),
            ("Scadenze", 7),
            ("Piani e fidi", 8),
            ("Investimenti e PAC", 9),
            ("Report e backup", 10),
        ]
        for text, index in nav_items:
            button = QPushButton(text)
            button.setObjectName("NavButton")
            button.clicked.connect(lambda checked=False, i=index: self._show_page(i))
            layout.addWidget(button)

        layout.addStretch()
        return sidebar

    def _show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        page = self.stack.currentWidget()
        refresh = getattr(page, "refresh", None)
        if callable(refresh):
            refresh()

    def _refresh_pages(self) -> None:
        for page in [
            self.dashboard_page,
            self.analysis_page,
            self.budgets_page,
            self.transactions_page,
            self.categories_page,
            self.accounts_page,
            self.debts_page,
            self.schedules_page,
            self.planning_page,
            self.wealth_page,
            self.reports_page,
        ]:
            refresh = getattr(page, "refresh", None)
            if callable(refresh):
                refresh()


class DashboardPage(QWidget):
    """Dashboard centrale con KPI e tabelle rapide."""

    def __init__(self, container: AppContainer) -> None:
        super().__init__()
        self.container = container
        self.cards: dict[str, MetricCard] = {}
        self.scope_filter = QComboBox()
        self.schedule_table = QTableWidget()
        self.debt_table = QTableWidget()
        self.transaction_table = QTableWidget()
        self.liquidity_chart = LiquidityChart()
        self.wealth_chart = BarChart()
        self.cashflow_chart = BarChart()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Dashboard")
        title.setObjectName("Title")
        subtitle = QLabel("Capisci subito liquidita, debiti e prossime uscite.")
        subtitle.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)

        self.scope_filter.addItems(
            [
                "Dashboard attuale",
                "Solo personale",
                "Solo agricolo",
                "Tutto",
            ]
        )
        self.scope_filter.currentTextChanged.connect(self.refresh)

        refresh = QPushButton("Aggiorna")
        refresh.setObjectName("PrimaryButton")
        refresh.clicked.connect(self.refresh)
        header.addLayout(title_box)
        header.addStretch()
        header.addWidget(QLabel("Vista"))
        header.addWidget(self.scope_filter)
        header.addWidget(refresh)
        layout.addLayout(header)

        grid = QGridLayout()
        specs = [
            ("liquidita", "Liquidita", "#34D399"),
            ("patrimonio", "Patrimonio netto", "#60A5FA"),
            ("investimenti", "Investimenti", "#A78BFA"),
            ("debiti", "Debiti residui", "#F87171"),
            ("uscite_7", "Uscite 7 giorni", "#FBBF24"),
            ("uscite_30", "Uscite 30 giorni", "#F59E0B"),
            ("uscite_365", "Uscite 12 mesi", "#A78BFA"),
            ("interessi", "Interessi annui stimati", "#FB7185"),
            ("saldo_minimo", "Saldo minimo 30 giorni", "#22D3EE"),
            ("iva_vendite", "IVA vendite", "#4ADE80"),
            ("iva_acquisti", "IVA acquisti/previste", "#F97316"),
            ("saldo_iva", "Saldo IVA operativo", "#38BDF8"),
        ]
        for index, (key, label, accent) in enumerate(specs):
            card = MetricCard(label, "0,00 EUR", accent)
            self.cards[key] = card
            grid.addWidget(card, index // 4, index % 4)
        layout.addLayout(grid)

        chart_tabs = QTabWidget()
        chart_tabs.addTab(self.liquidity_chart, "Liquidita prevista")
        chart_tabs.addTab(self.wealth_chart, "Composizione patrimonio")
        chart_tabs.addTab(self.cashflow_chart, "Entrate / uscite")
        layout.addWidget(chart_tabs)

        layout.addWidget(self._wrap_table("Ultimi movimenti", self.transaction_table), 1)

        tables = QHBoxLayout()
        tables.addWidget(self._wrap_table("Prossime scadenze", self.schedule_table))
        tables.addWidget(self._wrap_table("Debiti attivi", self.debt_table))
        layout.addLayout(tables, 1)

        self.refresh()

    def refresh(self) -> None:
        """Aggiorna KPI e tabelle."""

        scope = self._selected_scope()
        snapshot = self.container.dashboard_service.get_snapshot(date.today(), scope=scope)
        vat = self.container.dashboard_service.get_vat_summary(
            scope="agricolo" if scope == "dashboard" else scope
        )
        self.cards["liquidita"].set_value(format_money(snapshot.liquidita))
        investment_value = self.container.investments.portfolio_value()
        self.cards["patrimonio"].set_value(format_money(snapshot.patrimonio_netto + investment_value))
        self.cards["investimenti"].set_value(format_money(investment_value))
        self.cards["debiti"].set_value(format_money(snapshot.debiti_residui))
        self.cards["uscite_7"].set_value(format_money(snapshot.uscite_7_giorni))
        self.cards["uscite_30"].set_value(format_money(snapshot.uscite_30_giorni))
        self.cards["uscite_365"].set_value(format_money(snapshot.uscite_12_mesi))
        self.cards["interessi"].set_value(format_money(snapshot.interessi_annui_stimati))
        self.cards["saldo_minimo"].set_value(format_money(snapshot.saldo_minimo_30_giorni))
        self.cards["iva_vendite"].set_value(format_money(vat.iva_vendite))
        self.cards["iva_acquisti"].set_value(format_money(vat.iva_acquisti))
        self.cards["saldo_iva"].set_value(format_money(vat.saldo_iva))

        open_for_curve = self.container.repository.list_schedule_items(stato="aperta")
        curve = build_liquidity_curve(snapshot.liquidita, open_for_curve, date.today(), 365)
        self.liquidity_chart.set_points(curve)
        self.wealth_chart.set_items([
            ("Liquidita", snapshot.liquidita, "#22C55E"),
            ("Investimenti", investment_value, "#38BDF8"),
            ("Debiti", snapshot.debiti_residui, "#EF4444"),
        ])
        movements_for_chart = self.container.repository.list_transactions(limit=100_000)
        month_keys: list[tuple[int, int]] = []
        current_year, current_month = date.today().year, date.today().month
        for offset in range(5, -1, -1):
            index = current_year * 12 + current_month - 1 - offset
            month_keys.append((index // 12, index % 12 + 1))
        cash_items: list[tuple[str, Decimal, str]] = []
        for year, month in month_keys:
            income = sum((m.importo for m in movements_for_chart if m.data.year == year and m.data.month == month and m.importo > 0), Decimal("0"))
            expense = sum((abs(m.importo) for m in movements_for_chart if m.data.year == year and m.data.month == month and m.importo < 0), Decimal("0"))
            cash_items.extend([(f"{month:02d} E", income, "#22C55E"), (f"{month:02d} U", expense, "#EF4444")])
        self.cashflow_chart.set_items(cash_items)

        schedules = self._filter_schedules(
            self.container.repository.list_schedule_items(stato="aperta"), scope
        )[:10]
        self._fill_table(
            self.schedule_table,
            ["Data", "Quando", "Descrizione", "Ambito", "Dashboard", "Importo", "Priorita"],
            [
                [
                    item.data_scadenza.isoformat(),
                    due_status_label(item.data_scadenza),
                    item.descrizione,
                    item.ambito,
                    "si" if item.includi_dashboard else "no",
                    format_money(item.importo),
                    item.priorita,
                ]
                for item in schedules
            ],
        )

        debts = self._filter_debts(self.container.repository.list_debts(), scope)
        self._fill_table(
            self.debt_table,
            ["Nome", "Ambito", "Creditore", "Residuo", "Rata"],
            [
                [
                    debt.nome,
                    debt.ambito,
                    debt.creditore,
                    format_money(debt.capitale_residuo),
                    format_money(debt.rata),
                ]
                for debt in debts
            ],
        )

        account_names = {
            account.id: account.nome for account in self.container.repository.list_accounts()
        }
        category_names = {
            category.id: f"{category.macro} / {category.sotto}"
            for category in self.container.repository.list_categories(include_inactive=True)
        }
        transactions = self._filter_transactions(
            self.container.repository.list_transactions(limit=50), scope
        )[:12]
        self._fill_table(
            self.transaction_table,
            ["Data", "Tipo", "Nome pagamento", "Categoria", "Conto", "Importo"],
            [
                [
                    movement.data.isoformat(),
                    movement.tipo,
                    movement.descrizione,
                    category_names.get(movement.category_id, ""),
                    account_names.get(movement.account_id, ""),
                    format_money(abs(movement.importo)),
                ]
                for movement in transactions
            ],
        )
        self._color_transaction_rows(self.transaction_table, transactions)

    def _selected_scope(self) -> str:
        labels = {
            "Dashboard attuale": "dashboard",
            "Solo personale": "personale",
            "Solo agricolo": "agricolo",
            "Tutto": "tutto",
        }
        return labels[self.scope_filter.currentText()]

    @staticmethod
    def _filter_schedules(items: list[ScheduleItem], scope: str) -> list[ScheduleItem]:
        if scope == "personale":
            return [item for item in items if item.ambito == "personale"]
        if scope == "agricolo":
            return [item for item in items if item.ambito == "agricolo"]
        if scope == "tutto":
            return items
        return [item for item in items if item.includi_dashboard]

    @staticmethod
    def _filter_debts(debts: list[Debt], scope: str) -> list[Debt]:
        if scope == "personale":
            return [debt for debt in debts if debt.ambito == "personale"]
        if scope == "agricolo":
            return [debt for debt in debts if debt.ambito == "agricolo"]
        return debts

    @staticmethod
    def _filter_transactions(items: list[Transaction], scope: str) -> list[Transaction]:
        if scope == "personale":
            return [item for item in items if item.ambito == "personale"]
        if scope == "agricolo":
            return [item for item in items if item.ambito == "agricolo"]
        return items

    @staticmethod
    def _wrap_table(title: str, table: QTableWidget) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        label = QLabel(title)
        label.setObjectName("Subtitle")
        table.setAlternatingRowColors(True)
        layout.addWidget(label)
        layout.addWidget(table)
        return box

    @staticmethod
    def _wrap_chart(title: str, chart: QWidget) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        label = QLabel(title)
        label.setObjectName("Subtitle")
        layout.addWidget(label)
        layout.addWidget(chart)
        return box

    @staticmethod
    def _fill_table(table: QTableWidget, headers: list[str], rows: list[list[str]]) -> None:
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setRowCount(len(rows))
        table.setCornerButtonEnabled(False)
        table.verticalHeader().setVisible(False)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        for row_index, row in enumerate(rows):
            for col_index, value in enumerate(row):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() ^ Qt.ItemIsEditable)
                table.setItem(row_index, col_index, item)
        table.resizeColumnsToContents()

    @staticmethod
    def _color_transaction_rows(table: QTableWidget, rows: list[Transaction]) -> None:
        for row_index, movement in enumerate(rows):
            color = QColor("#22C55E") if movement.tipo == "entrata" else QColor("#991B1B")
            for col_index in range(table.columnCount()):
                item = table.item(row_index, col_index)
                if item is not None:
                    item.setForeground(color)

    @staticmethod
    def _fill_table_with_ids(
        table: QTableWidget, headers: list[str], rows: list[tuple[int, list[str]]]
    ) -> None:
        DashboardPage._fill_table(table, headers, [values for _, values in rows])
        for row_index, (record_id, _) in enumerate(rows):
            first_item = table.item(row_index, 0)
            if first_item is not None:
                first_item.setData(Qt.UserRole, record_id)


class AnalysisPage(QWidget):
    """Pagina analisi periodo per entrate, uscite e categorie."""

    def __init__(self, container: AppContainer) -> None:
        super().__init__()
        self.container = container
        self.cards: dict[str, MetricCard] = {}
        self.start_date = QDateEdit()
        self.end_date = QDateEdit()
        self.scope_filter = QComboBox()
        self.table = QTableWidget()
        self.chart = BarChart()
        self._build()
        self.refresh()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Analisi")
        title.setObjectName("Title")
        subtitle = QLabel("Entrate, uscite e netto per categoria nel periodo scelto.")
        subtitle.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)

        today = QDate.currentDate()
        self.start_date.setCalendarPopup(True)
        self.start_date.setDate(QDate(today.year(), today.month(), 1))
        self.end_date.setCalendarPopup(True)
        self.end_date.setDate(today)
        self.start_date.dateChanged.connect(lambda _date: self.refresh())
        self.end_date.dateChanged.connect(lambda _date: self.refresh())
        self.scope_filter.addItems(["Tutto", "Personale", "Agricolo"])
        self.scope_filter.currentTextChanged.connect(lambda _text: self.refresh())

        refresh = QPushButton("Aggiorna")
        refresh.setObjectName("PrimaryButton")
        refresh.clicked.connect(self.refresh)

        header.addLayout(title_box)
        header.addStretch()
        header.addWidget(QLabel("Da"))
        header.addWidget(self.start_date)
        header.addWidget(QLabel("A"))
        header.addWidget(self.end_date)
        header.addWidget(QLabel("Ambito"))
        header.addWidget(self.scope_filter)
        header.addWidget(refresh)
        layout.addLayout(header)

        grid = QGridLayout()
        specs = [
            ("entrate", "Entrate periodo", "#22C55E"),
            ("uscite", "Uscite periodo", "#991B1B"),
            ("netto", "Netto periodo", "#60A5FA"),
            ("movimenti", "Movimenti", "#FBBF24"),
        ]
        for index, (key, label, accent) in enumerate(specs):
            card = MetricCard(label, "0", accent)
            self.cards[key] = card
            grid.addWidget(card, 0, index)
        layout.addLayout(grid)

        layout.addWidget(DashboardPage._wrap_chart("Ripartizione spese per categoria", self.chart))
        layout.addWidget(DashboardPage._wrap_table("Riepilogo per categoria", self.table), 1)

    def refresh(self) -> None:
        start = self._date_from_qdate(self.start_date.date())
        end = self._date_from_qdate(self.end_date.date())
        scope = self._selected_scope()
        try:
            summaries = self.container.repository.list_category_period_summary(start, end, scope)
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))
            return

        total_income = sum((item.entrate for item in summaries), Decimal("0"))
        total_expenses = sum((item.uscite for item in summaries), Decimal("0"))
        total_net = sum((item.netto for item in summaries), Decimal("0"))
        total_movements = sum(item.movimenti for item in summaries)

        self.cards["entrate"].set_value(format_money(total_income))
        self.cards["uscite"].set_value(format_money(total_expenses))
        self.cards["netto"].set_value(format_money(total_net))
        self.cards["movimenti"].set_value(str(total_movements))

        DashboardPage._fill_table(
            self.table,
            ["Categoria", "Entrate", "Uscite", "Netto", "Movimenti"],
            [
                [
                    item.categoria,
                    format_money(item.entrate),
                    format_money(item.uscite),
                    format_money(item.netto),
                    str(item.movimenti),
                ]
                for item in summaries
            ],
        )
        self._color_net_column(summaries)
        self.chart.set_items([
            (item.categoria.split(" / ")[-1], item.uscite, "#F59E0B")
            for item in sorted(summaries, key=lambda value: value.uscite, reverse=True)[:8]
            if item.uscite > 0
        ])

    def _selected_scope(self) -> str:
        label = self.scope_filter.currentText()
        if label == "Personale":
            return "personale"
        if label == "Agricolo":
            return "agricolo"
        return "tutto"

    @staticmethod
    def _date_from_qdate(value: QDate) -> date:
        return date(value.year(), value.month(), value.day())

    def _color_net_column(self, summaries: list) -> None:
        for row_index, summary in enumerate(summaries):
            color = QColor("#22C55E") if summary.netto >= 0 else QColor("#991B1B")
            item = self.table.item(row_index, 3)
            if item is not None:
                item.setForeground(color)


class BudgetsPage(QWidget):
    """Pagina budget mensili per categoria."""

    def __init__(self, container: AppContainer, on_change: Callable[[], None]) -> None:
        super().__init__()
        self.container = container
        self.on_change = on_change
        self.table = QTableWidget()
        self.year = QSpinBox()
        self.month = QComboBox()
        self.scope_filter = QComboBox()
        self.cards: dict[str, MetricCard] = {}
        self._build()
        self.refresh()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Budget")
        title.setObjectName("Title")
        subtitle = QLabel("Limiti mensili per categoria confrontati con le uscite reali.")
        subtitle.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)

        add_button = QPushButton("Aggiungi budget")
        add_button.setObjectName("PrimaryButton")
        add_button.clicked.connect(self._add_budget)
        edit_button = QPushButton("Modifica")
        edit_button.clicked.connect(self._edit_budget)
        delete_button = QPushButton("Elimina")
        delete_button.clicked.connect(self._delete_budget)

        header.addLayout(title_box)
        header.addStretch()
        header.addWidget(add_button)
        header.addWidget(edit_button)
        header.addWidget(delete_button)
        layout.addLayout(header)

        filters = QHBoxLayout()
        today = QDate.currentDate()
        self.year.setRange(2000, 2100)
        self.year.setValue(today.year())
        self.year.valueChanged.connect(lambda _value: self.refresh())
        self.month.addItems(
            [
                "Gennaio",
                "Febbraio",
                "Marzo",
                "Aprile",
                "Maggio",
                "Giugno",
                "Luglio",
                "Agosto",
                "Settembre",
                "Ottobre",
                "Novembre",
                "Dicembre",
            ]
        )
        self.month.setCurrentIndex(today.month() - 1)
        self.month.currentIndexChanged.connect(lambda _index: self.refresh())
        self.scope_filter.addItems(["Tutto", "Personale", "Agricolo"])
        self.scope_filter.currentTextChanged.connect(lambda _text: self.refresh())
        filters.addWidget(QLabel("Anno"))
        filters.addWidget(self.year)
        filters.addWidget(QLabel("Mese"))
        filters.addWidget(self.month)
        filters.addWidget(QLabel("Ambito"))
        filters.addWidget(self.scope_filter)
        filters.addStretch()
        layout.addLayout(filters)

        grid = QGridLayout()
        specs = [
            ("previsto", "Budget previsto", "#60A5FA"),
            ("speso", "Speso reale", "#991B1B"),
            ("residuo", "Residuo", "#22C55E"),
            ("sforamenti", "Budget sforati", "#F87171"),
        ]
        for index, (key, label, accent) in enumerate(specs):
            card = MetricCard(label, "0", accent)
            self.cards[key] = card
            grid.addWidget(card, 0, index)
        layout.addLayout(grid)

        layout.addWidget(self.table, 1)

    def refresh(self) -> None:
        try:
            progress = self.container.repository.list_budget_progress(
                self.year.value(),
                self.month.currentIndex() + 1,
                self._selected_scope(),
            )
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))
            return

        total_planned = sum((item.importo_previsto for item in progress), Decimal("0"))
        total_spent = sum((item.speso for item in progress), Decimal("0"))
        total_residual = total_planned - total_spent
        overspent = sum(1 for item in progress if item.residuo < 0)
        self.cards["previsto"].set_value(format_money(total_planned))
        self.cards["speso"].set_value(format_money(total_spent))
        self.cards["residuo"].set_value(format_money(total_residual))
        self.cards["sforamenti"].set_value(str(overspent))

        DashboardPage._fill_table_with_ids(
            self.table,
            ["Categoria", "Ambito", "Previsto", "Speso", "Residuo", "%", "Note"],
            [
                (
                    item.budget_id,
                    [
                        item.categoria,
                        item.ambito,
                        format_money(item.importo_previsto),
                        format_money(item.speso),
                        format_money(item.residuo),
                        f"{item.percentuale}%",
                        item.note,
                    ],
                )
                for item in progress
            ],
        )
        self._color_budget_rows(progress)

    def _selected_scope(self) -> str:
        label = self.scope_filter.currentText()
        if label == "Personale":
            return "personale"
        if label == "Agricolo":
            return "agricolo"
        return "tutto"

    def _add_budget(self) -> None:
        categories = self.container.repository.list_categories()
        if not categories:
            QMessageBox.warning(
                self,
                "Categorie mancanti",
                "Crea prima almeno una categoria attiva.",
            )
            return
        dialog = BudgetDialog(
            self,
            categories,
            default_year=self.year.value(),
            default_month=self.month.currentIndex() + 1,
        )
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.create_monthly_budget(dialog.to_budget())
                self.on_change()
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _edit_budget(self) -> None:
        budget_id = selected_record_id(self.table)
        if budget_id is None:
            QMessageBox.information(self, "Selezione mancante", "Seleziona un budget.")
            return

        try:
            budget = self.container.repository.get_monthly_budget(budget_id)
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))
            return

        dialog = BudgetDialog(
            self,
            self.container.repository.list_categories(include_inactive=True),
            budget=budget,
        )
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.update_monthly_budget(dialog.to_budget())
                self.on_change()
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _delete_budget(self) -> None:
        budget_id = selected_record_id(self.table)
        if budget_id is None:
            QMessageBox.information(self, "Selezione mancante", "Seleziona un budget.")
            return

        answer = QMessageBox.question(
            self,
            "Eliminare budget",
            "Vuoi eliminare il budget selezionato?",
        )
        if answer != QMessageBox.Yes:
            return

        try:
            self.container.repository.delete_monthly_budget(budget_id)
            self.on_change()
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))

    def _color_budget_rows(self, progress: list) -> None:
        for row_index, item in enumerate(progress):
            color = QColor("#991B1B") if item.residuo < 0 else QColor("#22C55E")
            for col_index in [4, 5]:
                cell = self.table.item(row_index, col_index)
                if cell is not None:
                    cell.setForeground(color)


class TransactionsPage(QWidget):
    """Pagina movimenti manuali e storico contabile."""

    def __init__(self, container: AppContainer, on_change: Callable[[], None]) -> None:
        super().__init__()
        self.container = container
        self.on_change = on_change
        self.table = QTableWidget()
        self.type_filter = QComboBox()
        self.account_filter = QComboBox()
        self.category_filter = QComboBox()
        self.scope_filter = QComboBox()
        self.start_date = QDateEdit()
        self.end_date = QDateEdit()
        self._build()
        self.refresh()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Movimenti")
        title.setObjectName("Title")
        subtitle = QLabel("Registro entrate e uscite con saldo conto aggiornato.")
        subtitle.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)

        add_button = QPushButton("Aggiungi movimento")
        add_button.setObjectName("PrimaryButton")
        add_button.clicked.connect(self._add_transaction)
        edit_button = QPushButton("Modifica")
        edit_button.clicked.connect(self._edit_transaction)
        delete_button = QPushButton("Elimina")
        delete_button.clicked.connect(self._delete_transaction)
        transfer_button = QPushButton("Trasferimento")
        transfer_button.clicked.connect(self._add_transfer)
        header.addLayout(title_box)
        header.addStretch()
        header.addWidget(add_button)
        header.addWidget(transfer_button)
        header.addWidget(edit_button)
        header.addWidget(delete_button)
        layout.addLayout(header)

        filters = QHBoxLayout()
        self.type_filter.addItems(["Tutto", "Entrate", "Uscite"])
        self.type_filter.currentTextChanged.connect(lambda _text: self.refresh())
        self.account_filter.currentIndexChanged.connect(lambda _index: self.refresh())
        self.category_filter.currentIndexChanged.connect(lambda _index: self.refresh())
        self.scope_filter.addItems(["Tutto", "Personale", "Agricolo"])
        self.scope_filter.currentTextChanged.connect(lambda _text: self.refresh())
        self.start_date.setCalendarPopup(True)
        self.start_date.setDate(QDate(date.today().year, 1, 1))
        self.end_date.setCalendarPopup(True)
        self.end_date.setDate(QDate.currentDate())
        self.start_date.dateChanged.connect(lambda _value: self.refresh())
        self.end_date.dateChanged.connect(lambda _value: self.refresh())
        filters.addWidget(QLabel("Tipo"))
        filters.addWidget(self.type_filter)
        filters.addWidget(QLabel("Conto"))
        filters.addWidget(self.account_filter)
        filters.addWidget(QLabel("Categoria"))
        filters.addWidget(self.category_filter)
        filters.addWidget(QLabel("Da"))
        filters.addWidget(self.start_date)
        filters.addWidget(QLabel("A"))
        filters.addWidget(self.end_date)
        filters.addWidget(QLabel("Ambito"))
        filters.addWidget(self.scope_filter)
        filters.addStretch()
        layout.addLayout(filters)

        layout.addWidget(self.table, 1)

    def refresh(self) -> None:
        accounts = self.container.repository.list_accounts()
        current_account_id = self.account_filter.currentData()
        categories = self.container.repository.list_categories()
        all_categories = self.container.repository.list_categories(include_inactive=True)
        current_category_id = self.category_filter.currentData()
        self.account_filter.blockSignals(True)
        self.account_filter.clear()
        self.account_filter.addItem("Tutti i conti", None)
        for account in accounts:
            self.account_filter.addItem(account.nome, account.id)
        if current_account_id is not None:
            index = self.account_filter.findData(current_account_id)
            if index >= 0:
                self.account_filter.setCurrentIndex(index)
        self.account_filter.blockSignals(False)

        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem("Tutte le categorie", None)
        for category in categories:
            self.category_filter.addItem(
                f"{category.macro} / {category.sotto}",
                category.id,
            )
        if current_category_id is not None:
            index = self.category_filter.findData(current_category_id)
            if index >= 0:
                self.category_filter.setCurrentIndex(index)
        self.category_filter.blockSignals(False)

        account_names = {account.id: account.nome for account in accounts}
        category_names = {
            category.id: f"{category.macro} / {category.sotto}" for category in all_categories
        }
        transactions = self.container.repository.list_transactions(
            limit=500,
            tipo=self._selected_type(),
            account_id=self.account_filter.currentData(),
            category_id=self.category_filter.currentData(),
            start_date=date(self.start_date.date().year(), self.start_date.date().month(), self.start_date.date().day()),
            end_date=date(self.end_date.date().year(), self.end_date.date().month(), self.end_date.date().day()),
            scope=self.scope_filter.currentText().lower(),
        )
        DashboardPage._fill_table_with_ids(
            self.table,
            [
                "Data",
                "Tipo",
                "Nome pagamento",
                "Categoria",
                "Conto",
                "Importo",
                "Ambito",
                "Origine",
                "Tags",
            ],
            [
                (
                    movement.id or 0,
                    [
                        movement.data.isoformat(),
                        movement.tipo,
                        movement.descrizione,
                        category_names.get(movement.category_id, ""),
                        account_names.get(movement.account_id, ""),
                        format_money(abs(movement.importo)),
                        movement.ambito,
                        movement.origine,
                        movement.tags,
                    ],
                )
                for movement in transactions
            ],
        )
        DashboardPage._color_transaction_rows(self.table, transactions)

    def _selected_type(self) -> str:
        label = self.type_filter.currentText()
        if label == "Entrate":
            return "entrata"
        if label == "Uscite":
            return "uscita"
        return "tutto"

    def _add_transaction(self) -> None:
        accounts = self.container.repository.list_accounts()
        if not accounts:
            QMessageBox.warning(
                self,
                "Nessun conto",
                "Crea prima almeno un conto per registrare un movimento.",
            )
            return

        dialog = TransactionDialog(self, accounts, self.container.repository.list_categories())
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.create_transaction(dialog.to_transaction())
                self.on_change()
                QMessageBox.information(self, "Movimento registrato", "Saldo conto aggiornato.")
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _add_transfer(self) -> None:
        accounts = [item for item in self.container.repository.list_accounts() if item.attivo]
        if len(accounts) < 2:
            QMessageBox.warning(self, "Conti insufficienti", "Servono almeno due conti attivi.")
            return
        labels = [item.nome for item in accounts]
        source_label, ok = QInputDialog.getItem(self, "Trasferimento", "Conto origine", labels, 0, False)
        if not ok:
            return
        destination_labels = [label for label in labels if label != source_label]
        destination_label, ok = QInputDialog.getItem(self, "Trasferimento", "Conto destinazione", destination_labels, 0, False)
        if not ok:
            return
        amount, ok = QInputDialog.getDouble(self, "Trasferimento", "Importo", 100, 0.01, 1_000_000_000, 2)
        if not ok:
            return
        description, ok = QInputDialog.getText(self, "Trasferimento", "Descrizione", text="Trasferimento tra conti")
        if not ok:
            return
        source = next(item for item in accounts if item.nome == source_label)
        destination = next(item for item in accounts if item.nome == destination_label)
        try:
            self.container.repository.create_transfer(
                int(source.id), int(destination.id), Decimal(str(amount)), date.today(), description
            )
            self.on_change()
            QMessageBox.information(self, "Trasferimento registrato", "Entrambi i saldi sono stati aggiornati.")
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))

    def _edit_transaction(self) -> None:
        transaction_id = selected_record_id(self.table)
        if transaction_id is None:
            QMessageBox.information(self, "Selezione mancante", "Seleziona un movimento.")
            return

        try:
            transaction = self.container.repository.get_transaction(transaction_id)
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))
            return

        accounts = self.container.repository.list_accounts()
        dialog = TransactionDialog(
            self,
            accounts,
            self.container.repository.list_categories(include_inactive=True),
            transaction,
        )
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.update_transaction(dialog.to_transaction())
                self.on_change()
                QMessageBox.information(self, "Movimento aggiornato", "Saldo conto riallineato.")
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _delete_transaction(self) -> None:
        transaction_id = selected_record_id(self.table)
        if transaction_id is None:
            QMessageBox.information(self, "Selezione mancante", "Seleziona un movimento.")
            return

        answer = QMessageBox.question(
            self,
            "Eliminare movimento",
            "Vuoi eliminare il movimento selezionato e stornarlo dal saldo conto?",
        )
        if answer != QMessageBox.Yes:
            return

        try:
            self.container.repository.delete_transaction(transaction_id)
            self.on_change()
            QMessageBox.information(self, "Movimento eliminato", "Saldo conto riallineato.")
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))


class AccountsPage(QWidget):
    """Pagina conti."""

    def __init__(self, container: AppContainer) -> None:
        super().__init__()
        self.container = container
        self.table = QTableWidget()
        self._build("Conti", "Aggiungi conto", self._add_account)
        self.refresh()

    def _build(self, title_text: str, action_text: str, action: Callable[[], None]) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        header = QHBoxLayout()
        title = QLabel(title_text)
        title.setObjectName("Title")
        add_button = QPushButton(action_text)
        add_button.setObjectName("PrimaryButton")
        add_button.clicked.connect(action)
        edit_button = QPushButton("Modifica")
        edit_button.clicked.connect(self._edit_account)
        delete_button = QPushButton("Elimina")
        delete_button.clicked.connect(self._delete_account)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(add_button)
        header.addWidget(edit_button)
        header.addWidget(delete_button)
        layout.addLayout(header)
        layout.addWidget(self.table)

    def refresh(self) -> None:
        accounts = self.container.repository.list_accounts()
        DashboardPage._fill_table_with_ids(
            self.table,
            ["Nome", "Tipo", "Ambito", "Dashboard", "IVA", "Saldo", "Valuta", "Note"],
            [
                (
                    a.id or 0,
                    [
                    a.nome,
                    a.tipo,
                    a.ambito,
                    "si" if a.includi_dashboard else "no",
                    "si" if a.iva_attiva else "no",
                    format_money(a.saldo_corrente),
                    a.valuta,
                    a.note,
                    ],
                )
                for a in accounts
            ],
        )

    def _add_account(self) -> None:
        dialog = AccountDialog(self)
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.create_account(dialog.to_account())
                self.refresh()
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _edit_account(self) -> None:
        account_id = selected_record_id(self.table)
        if account_id is None:
            QMessageBox.information(self, "Seleziona una riga", "Seleziona prima un conto.")
            return

        account = self.container.repository.get_account(account_id)
        dialog = AccountDialog(self, account)
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.update_account(dialog.to_account())
                self.refresh()
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _delete_account(self) -> None:
        account_id = selected_record_id(self.table)
        if account_id is None:
            QMessageBox.information(self, "Seleziona una riga", "Seleziona prima un conto.")
            return

        account = self.container.repository.get_account(account_id)
        answer = QMessageBox.question(
            self,
            "Conferma eliminazione",
            f"Eliminare il conto '{account.nome}'?",
        )
        if answer != QMessageBox.Yes:
            return

        try:
            self.container.repository.delete_account(account_id)
            self.refresh()
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))


class CategoriesPage(QWidget):
    """Pagina per gestire le categorie operative."""

    def __init__(self, container: AppContainer, on_change: Callable[[], None]) -> None:
        super().__init__()
        self.container = container
        self.on_change = on_change
        self.table = QTableWidget()
        self._build()
        self.refresh()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Categorie")
        title.setObjectName("Title")
        subtitle = QLabel("Macro e sotto-categorie usate per movimenti e scadenze.")
        subtitle.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)

        add_button = QPushButton("Aggiungi categoria")
        add_button.setObjectName("PrimaryButton")
        add_button.clicked.connect(self._add_category)
        edit_button = QPushButton("Modifica")
        edit_button.clicked.connect(self._edit_category)
        deactivate_button = QPushButton("Disattiva")
        deactivate_button.clicked.connect(self._deactivate_category)

        header.addLayout(title_box)
        header.addStretch()
        header.addWidget(add_button)
        header.addWidget(edit_button)
        header.addWidget(deactivate_button)
        layout.addLayout(header)
        layout.addWidget(self.table)

    def refresh(self) -> None:
        categories = self.container.repository.list_categories(include_inactive=True)
        DashboardPage._fill_table_with_ids(
            self.table,
            ["Macro", "Sotto-categoria", "Stato"],
            [
                (
                    category.id or 0,
                    [
                        category.macro,
                        category.sotto,
                        "attiva" if category.attivo else "disattivata",
                    ],
                )
                for category in categories
            ],
        )

    def _add_category(self) -> None:
        dialog = CategoryDialog(self)
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.create_category(dialog.to_category())
                self.on_change()
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _edit_category(self) -> None:
        category_id = selected_record_id(self.table)
        if category_id is None:
            QMessageBox.information(self, "Selezione mancante", "Seleziona una categoria.")
            return

        try:
            category = self.container.repository.get_category(category_id)
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))
            return

        dialog = CategoryDialog(self, category)
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.update_category(dialog.to_category())
                self.on_change()
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _deactivate_category(self) -> None:
        category_id = selected_record_id(self.table)
        if category_id is None:
            QMessageBox.information(self, "Selezione mancante", "Seleziona una categoria.")
            return

        category = self.container.repository.get_category(category_id)
        answer = QMessageBox.question(
            self,
            "Disattivare categoria",
            f"Disattivare la categoria '{category.macro} / {category.sotto}'?\n"
            "I movimenti storici resteranno leggibili.",
        )
        if answer != QMessageBox.Yes:
            return

        try:
            self.container.repository.deactivate_category(category_id)
            self.on_change()
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))


class DebtsPage(QWidget):
    """Pagina debiti e mutui."""

    def __init__(self, container: AppContainer) -> None:
        super().__init__()
        self.container = container
        self.table = QTableWidget()
        self._build()
        self.refresh()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        header = QHBoxLayout()
        title = QLabel("Debiti")
        title.setObjectName("Title")
        add_button = QPushButton("Aggiungi debito")
        add_button.setObjectName("PrimaryButton")
        add_button.clicked.connect(self._add_debt)
        edit_button = QPushButton("Modifica")
        edit_button.clicked.connect(self._edit_debt)
        pay_button = QPushButton("Registra pagamento")
        pay_button.clicked.connect(self._pay_debt)
        delete_button = QPushButton("Elimina")
        delete_button.clicked.connect(self._delete_debt)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(add_button)
        header.addWidget(edit_button)
        header.addWidget(pay_button)
        header.addWidget(delete_button)
        layout.addLayout(header)
        layout.addWidget(self.table)

    def refresh(self) -> None:
        debts = self.container.repository.list_debts()
        DashboardPage._fill_table_with_ids(
            self.table,
            ["Tipo", "Nome", "Creditore", "Residuo/Usato", "Tasso", "Rata/Interessi", "Scadenza"],
            [
                (
                    d.id or 0,
                    [
                    d.tipo_debito,
                    d.nome,
                    d.creditore,
                    format_money(d.capitale_residuo),
                    f"{d.tasso_annuo}%",
                    format_money(d.rata),
                    d.prossima_scadenza.isoformat() if d.prossima_scadenza else "",
                    ],
                )
                for d in debts
            ],
        )

    def _add_debt(self) -> None:
        dialog = DebtDialog(self)
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.create_debt(dialog.to_debt())
                self.refresh()
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _edit_debt(self) -> None:
        debt_id = selected_record_id(self.table)
        if debt_id is None:
            QMessageBox.information(self, "Seleziona una riga", "Seleziona prima un debito.")
            return

        debt = self.container.repository.get_debt(debt_id)
        dialog = DebtDialog(self, debt)
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.update_debt(dialog.to_debt())
                self.refresh()
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _pay_debt(self) -> None:
        debt_id = selected_record_id(self.table)
        if debt_id is None:
            QMessageBox.information(self, "Seleziona una riga", "Seleziona prima un debito.")
            return

        debt = self.container.repository.get_debt(debt_id)
        accounts = self.container.repository.list_accounts()
        default_amount = min(debt.rata, debt.capitale_residuo)
        while True:
            dialog = PaymentDialog(
                self,
                accounts=accounts,
                title=f"Pagamento debito: {debt.nome}",
                amount=default_amount,
                default_account_id=debt.account_id,
                allow_amount_edit=True,
                require_account=True,
                max_amount=debt.capitale_residuo,
            )
            if dialog.exec() != QDialog.Accepted:
                return

            account_id = dialog.account_id()
            amount = dialog.amount()
            if account_id is None:
                QMessageBox.warning(self, "Conto obbligatorio", "Scegli il conto di pagamento.")
                continue
            if not self._confirm_if_insufficient_balance(account_id, amount):
                continue

            try:
                self.container.repository.pay_debt(debt_id, account_id, amount)
                self.refresh()
                QMessageBox.information(self, "Pagamento registrato", "Movimento creato e debito aggiornato.")
                return
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))
                return

    def _delete_debt(self) -> None:
        debt_id = selected_record_id(self.table)
        if debt_id is None:
            QMessageBox.information(self, "Seleziona una riga", "Seleziona prima un debito.")
            return

        debt = self.container.repository.get_debt(debt_id)
        answer = QMessageBox.question(
            self,
            "Conferma eliminazione",
            f"Eliminare il debito '{debt.nome}'?",
        )
        if answer != QMessageBox.Yes:
            return

        try:
            self.container.repository.delete_debt(debt_id)
            self.refresh()
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))

    def _confirm_if_insufficient_balance(self, account_id: int, amount: Decimal) -> bool:
        account = self.container.repository.get_account(account_id)
        if account.saldo_corrente >= amount:
            return True

        deficit = amount - account.saldo_corrente
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Saldo insufficiente")
        box.setText(
            "Il conto selezionato non ha saldo sufficiente.\n\n"
            f"Conto: {account.nome}\n"
            f"Saldo disponibile: {format_money(account.saldo_corrente)}\n"
            f"Importo pagamento: {format_money(amount)}\n"
            f"Scoperto previsto: {format_money(deficit)}"
        )
        confirm = box.addButton("Conferma comunque", QMessageBox.ButtonRole.AcceptRole)
        change = box.addButton("Cambia conto", QMessageBox.ButtonRole.ActionRole)
        cancel = box.addButton("Annulla", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is confirm:
            return True
        if clicked is change:
            return False
        if clicked is cancel:
            return False
        return False


class SchedulesPage(QWidget):
    """Pagina scadenze."""

    def __init__(self, container: AppContainer) -> None:
        super().__init__()
        self.container = container
        self.tabs = QTabWidget()
        self.open_table = QTableWidget()
        self.paid_table = QTableWidget()
        self._build()
        self.refresh()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        header = QHBoxLayout()
        title = QLabel("Scadenze")
        title.setObjectName("Title")
        add_button = QPushButton("Aggiungi scadenza")
        add_button.setObjectName("PrimaryButton")
        add_button.clicked.connect(self._add_schedule)
        edit_button = QPushButton("Modifica")
        edit_button.clicked.connect(self._edit_schedule)
        paid_button = QPushButton("Segna pagata")
        paid_button.clicked.connect(self._mark_paid)
        delete_button = QPushButton("Elimina")
        delete_button.clicked.connect(self._delete_schedule)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(add_button)
        header.addWidget(edit_button)
        header.addWidget(paid_button)
        header.addWidget(delete_button)
        layout.addLayout(header)
        self.tabs.addTab(self.open_table, "Da pagare")
        self.tabs.addTab(self.paid_table, "Gia pagate")
        layout.addWidget(self.tabs)

    def refresh(self) -> None:
        open_items = self.container.repository.list_schedule_items(stato="aperta")
        paid_items = self.container.repository.list_schedule_items(stato="pagata")
        accounts = self.container.repository.list_accounts()
        account_names = {account.id: account.nome for account in accounts}
        category_names = {
            category.id: f"{category.macro} / {category.sotto}"
            for category in self.container.repository.list_categories(include_inactive=True)
        }
        self._fill_schedule_table(
            self.open_table,
            open_items,
            account_names,
            category_names,
            include_payment=False,
        )
        self._fill_schedule_table(
            self.paid_table,
            paid_items,
            account_names,
            category_names,
            include_payment=True,
        )

    def _fill_schedule_table(
        self,
        table: QTableWidget,
        items: list[ScheduleItem],
        account_names: dict[int | None, str],
        category_names: dict[int | None, str],
        include_payment: bool,
    ) -> None:
        headers = [
            "Data",
            "Quando",
            "Descrizione",
            "Categoria",
            "Ricorrenza",
            "Conto pagamento",
            "Ambito",
            "Dashboard",
            "Importo",
            "IVA",
            "Stato",
            "Priorita",
        ]
        if include_payment:
            headers.append("Movimento")

        DashboardPage._fill_table_with_ids(
            table,
            headers,
            [
                (
                    item.id or 0,
                    [
                        item.data_scadenza.isoformat(),
                        due_status_label(item.data_scadenza),
                        item.descrizione,
                        category_names.get(item.category_id, ""),
                        item.ricorrenza,
                        account_names.get(item.account_id, ""),
                        item.ambito,
                        "si" if item.includi_dashboard else "no",
                        format_money(item.importo),
                        format_money(item.iva_importo),
                        item.stato,
                        item.priorita,
                    ]
                    + (
                        [
                            str(item.payment_transaction_id)
                            if item.payment_transaction_id is not None
                            else ""
                        ]
                        if include_payment
                        else []
                    ),
                )
                for item in items
            ],
        )

    def _add_schedule(self) -> None:
        dialog = ScheduleDialog(
            self,
            accounts=self.container.repository.list_accounts(),
            categories=self.container.repository.list_categories(),
        )
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.create_schedule_item(dialog.to_schedule())
                self.refresh()
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _edit_schedule(self) -> None:
        item_id = selected_record_id(self._current_table())
        if item_id is None:
            QMessageBox.information(self, "Seleziona una riga", "Seleziona prima una scadenza.")
            return

        item = self.container.repository.get_schedule_item(item_id)
        dialog = ScheduleDialog(
            self,
            item,
            self.container.repository.list_accounts(),
            self.container.repository.list_categories(include_inactive=True),
        )
        if dialog.exec() == QDialog.Accepted:
            try:
                self.container.repository.update_schedule_item(dialog.to_schedule())
                self.refresh()
            except AppError as exc:
                QMessageBox.warning(self, "Errore", str(exc))

    def _mark_paid(self) -> None:
        if self.tabs.currentWidget() is self.paid_table:
            QMessageBox.information(
                self,
                "Scadenza gia pagata",
                "Questa scadenza e gia nella tab delle pagate.",
            )
            return

        item_id = selected_record_id(self.open_table)
        if item_id is None:
            QMessageBox.information(self, "Seleziona una riga", "Seleziona prima una scadenza.")
            return

        item = self.container.repository.get_schedule_item(item_id)
        accounts = self.container.repository.list_accounts()
        while True:
            dialog = PaymentDialog(
                self,
                accounts=accounts,
                title=f"Pagamento scadenza: {item.descrizione}",
                amount=item.importo,
                default_account_id=item.account_id,
                allow_amount_edit=False,
                require_account=False,
            )
            if dialog.exec() != QDialog.Accepted:
                return

            account_id = dialog.account_id()
            if account_id is not None and not self._confirm_if_insufficient_balance(account_id, item.importo):
                continue
            break

        try:
            next_id = self.container.repository.mark_schedule_paid(item_id, account_id=account_id)
            self.refresh()
            self.tabs.setCurrentWidget(self.paid_table)
            if next_id is not None:
                QMessageBox.information(
                    self,
                    "Scadenza ricorrente",
                    "Scadenza pagata. Ho creato automaticamente la prossima ricorrenza.",
                )
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))

    def _confirm_if_insufficient_balance(self, account_id: int, amount: Decimal) -> bool:
        account = self.container.repository.get_account(account_id)
        if account.saldo_corrente >= amount:
            return True

        deficit = amount - account.saldo_corrente
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Saldo insufficiente")
        box.setText(
            "Il conto selezionato non ha saldo sufficiente.\n\n"
            f"Conto: {account.nome}\n"
            f"Saldo disponibile: {format_money(account.saldo_corrente)}\n"
            f"Importo pagamento: {format_money(amount)}\n"
            f"Scoperto previsto: {format_money(deficit)}"
        )
        confirm = box.addButton("Conferma comunque", QMessageBox.ButtonRole.AcceptRole)
        change = box.addButton("Cambia conto", QMessageBox.ButtonRole.ActionRole)
        cancel = box.addButton("Annulla", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is confirm:
            return True
        if clicked is change:
            return False
        if clicked is cancel:
            return False
        return False

    def _delete_schedule(self) -> None:
        item_id = selected_record_id(self._current_table())
        if item_id is None:
            QMessageBox.information(self, "Seleziona una riga", "Seleziona prima una scadenza.")
            return

        item = self.container.repository.get_schedule_item(item_id)
        answer = QMessageBox.question(
            self,
            "Conferma eliminazione",
            f"Eliminare la scadenza '{item.descrizione}'?",
        )
        if answer != QMessageBox.Yes:
            return

        try:
            self.container.repository.delete_schedule_item(item_id)
            self.refresh()
        except AppError as exc:
            QMessageBox.warning(self, "Errore", str(exc))

    def _current_table(self) -> QTableWidget:
        table = self.tabs.currentWidget()
        return table if isinstance(table, QTableWidget) else self.open_table


class BudgetDialog(QDialog):
    """Dialog per creare o modificare un budget mensile."""

    def __init__(
        self,
        parent: QWidget,
        categories: list[Category],
        default_year: Optional[int] = None,
        default_month: Optional[int] = None,
        budget: Optional[MonthlyBudget] = None,
    ) -> None:
        super().__init__(parent)
        self.categories = categories
        self.budget = budget
        self.setWindowTitle("Modifica budget" if budget else "Nuovo budget")
        today = QDate.currentDate()
        self.year = QSpinBox()
        self.year.setRange(2000, 2100)
        self.year.setValue(default_year or today.year())
        self.month = QComboBox()
        self.month.addItems(
            [
                "Gennaio",
                "Febbraio",
                "Marzo",
                "Aprile",
                "Maggio",
                "Giugno",
                "Luglio",
                "Agosto",
                "Settembre",
                "Ottobre",
                "Novembre",
                "Dicembre",
            ]
        )
        self.month.setCurrentIndex((default_month or today.month()) - 1)
        self.category = QComboBox()
        for category in self.categories:
            self.category.addItem(f"{category.macro} / {category.sotto}", category.id)
        self.amount = QDoubleSpinBox()
        self.amount.setMaximum(1_000_000_000)
        self.amount.setDecimals(2)
        self.amount.setMinimum(0.01)
        self.scope = QComboBox()
        self.scope.addItems(["personale", "agricolo"])
        self.note = QLineEdit()
        self._build()
        if budget:
            self._load_budget(budget)

    def _build(self) -> None:
        layout = QFormLayout(self)
        layout.addRow("Anno", self.year)
        layout.addRow("Mese", self.month)
        layout.addRow("Categoria", self.category)
        layout.addRow("Budget previsto", self.amount)
        layout.addRow("Ambito", self.scope)
        layout.addRow("Note", self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def accept(self) -> None:
        if self.category.currentData() is None:
            QMessageBox.warning(self, "Categoria obbligatoria", "Scegli una categoria.")
            return
        if self.amount.value() <= 0:
            QMessageBox.warning(self, "Importo non valido", "Il budget deve essere positivo.")
            return
        super().accept()

    def to_budget(self) -> MonthlyBudget:
        return MonthlyBudget(
            id=self.budget.id if self.budget else None,
            anno=self.year.value(),
            mese=self.month.currentIndex() + 1,
            category_id=int(self.category.currentData()),
            importo_previsto=Decimal(str(self.amount.value())),
            ambito=self.scope.currentText(),
            note=self.note.text().strip(),
        )

    def _load_budget(self, budget: MonthlyBudget) -> None:
        self.year.setValue(budget.anno)
        self.month.setCurrentIndex(budget.mese - 1)
        category_index = self.category.findData(budget.category_id)
        if category_index >= 0:
            self.category.setCurrentIndex(category_index)
        self.amount.setValue(float(budget.importo_previsto))
        self.scope.setCurrentText(budget.ambito)
        self.note.setText(budget.note)


class TransactionDialog(QDialog):
    """Dialog per registrare entrate e uscite manuali."""

    def __init__(
        self,
        parent: QWidget,
        accounts: list[Account],
        categories: list[Category],
        transaction: Optional[Transaction] = None,
    ) -> None:
        super().__init__(parent)
        self.accounts = accounts
        self.categories = categories
        self.transaction = transaction
        self.setWindowTitle("Modifica movimento" if transaction else "Nuovo movimento")
        self.data = QDateEdit()
        self.data.setCalendarPopup(True)
        self.data.setDate(QDate.currentDate())
        self.tipo = QComboBox()
        self.tipo.addItems(["entrata", "uscita"])
        self.account = QComboBox()
        for account in self.accounts:
            self.account.addItem(
                f"{account.nome} - saldo {format_money(account.saldo_corrente)}",
                account.id,
            )
        self.category = QComboBox()
        self.category.addItem("Nessuna categoria", None)
        for category in self.categories:
            self.category.addItem(f"{category.macro} / {category.sotto}", category.id)
        self.descrizione = QLineEdit()
        self.importo = QDoubleSpinBox()
        self.importo.setMaximum(1_000_000_000)
        self.importo.setDecimals(2)
        self.importo.setMinimum(0.01)
        self.ambito = QComboBox()
        self.ambito.addItems(["personale", "agricolo"])
        self.iva_aliquota = QDoubleSpinBox()
        self.iva_aliquota.setMaximum(100)
        self.iva_aliquota.setDecimals(2)
        self.tags = QLineEdit()
        self._build()
        self._load_transaction()

    def _build(self) -> None:
        layout = QFormLayout(self)
        layout.addRow("Data", self.data)
        layout.addRow("Tipo", self.tipo)
        layout.addRow("Conto", self.account)
        layout.addRow("Categoria", self.category)
        layout.addRow("Descrizione", self.descrizione)
        layout.addRow("Importo", self.importo)
        layout.addRow("Ambito", self.ambito)
        layout.addRow("IVA %", self.iva_aliquota)
        layout.addRow("Tags", self.tags)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def accept(self) -> None:
        if not self.descrizione.text().strip():
            QMessageBox.warning(self, "Descrizione obbligatoria", "Inserisci il nome del pagamento.")
            return
        super().accept()

    def to_transaction(self) -> Transaction:
        qdate = self.data.date()
        amount = Decimal(str(self.importo.value()))
        iva_rate = Decimal(str(self.iva_aliquota.value()))
        imponibile = amount / (Decimal("1") + iva_rate / Decimal("100")) if iva_rate else amount
        iva_importo = amount - imponibile
        return Transaction(
            id=self.transaction.id if self.transaction else None,
            data=date(qdate.year(), qdate.month(), qdate.day()),
            account_id=int(self.account.currentData()),
            importo=amount,
            tipo=self.tipo.currentText(),
            category_id=self.category.currentData(),
            descrizione=self.descrizione.text().strip(),
            tags=self.tags.text().strip(),
            origine="manuale",
            ambito=self.ambito.currentText(),
            imponibile=imponibile,
            iva_aliquota=iva_rate,
            iva_importo=iva_importo,
        )

    def _load_transaction(self) -> None:
        if self.transaction is None:
            return

        self.data.setDate(
            QDate(
                self.transaction.data.year,
                self.transaction.data.month,
                self.transaction.data.day,
            )
        )
        type_index = self.tipo.findText(self.transaction.tipo)
        if type_index >= 0:
            self.tipo.setCurrentIndex(type_index)
        account_index = self.account.findData(self.transaction.account_id)
        if account_index >= 0:
            self.account.setCurrentIndex(account_index)
        category_index = self.category.findData(self.transaction.category_id)
        if category_index >= 0:
            self.category.setCurrentIndex(category_index)
        self.descrizione.setText(self.transaction.descrizione)
        self.importo.setValue(float(abs(self.transaction.importo)))
        ambito_index = self.ambito.findText(self.transaction.ambito)
        if ambito_index >= 0:
            self.ambito.setCurrentIndex(ambito_index)
        self.iva_aliquota.setValue(float(self.transaction.iva_aliquota))
        self.tags.setText(self.transaction.tags)


class PaymentDialog(QDialog):
    """Dialog compatto per scegliere conto e importo di pagamento."""

    def __init__(
        self,
        parent: QWidget,
        accounts: list[Account],
        title: str,
        amount: Decimal,
        default_account_id: Optional[int] = None,
        allow_amount_edit: bool = False,
        require_account: bool = True,
        max_amount: Optional[Decimal] = None,
    ) -> None:
        super().__init__(parent)
        self.accounts = accounts
        self.require_account = require_account
        self.setWindowTitle(title)

        self.account = QComboBox()
        if not require_account:
            self.account.addItem("Nessun movimento sul conto", None)
        for account in self.accounts:
            self.account.addItem(
                f"{account.nome} - saldo {format_money(account.saldo_corrente)}",
                account.id,
            )
        if default_account_id is not None:
            index = self.account.findData(default_account_id)
            if index >= 0:
                self.account.setCurrentIndex(index)

        self.payment_amount = QDoubleSpinBox()
        self.payment_amount.setDecimals(2)
        self.payment_amount.setMaximum(float(max_amount or Decimal("1000000000")))
        self.payment_amount.setValue(float(amount))
        self.payment_amount.setEnabled(allow_amount_edit)

        layout = QFormLayout(self)
        layout.addRow("Conto", self.account)
        layout.addRow("Importo", self.payment_amount)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def accept(self) -> None:
        if self.require_account and self.account.currentData() is None:
            QMessageBox.warning(self, "Conto obbligatorio", "Scegli il conto di pagamento.")
            return
        super().accept()

    def account_id(self) -> Optional[int]:
        value = self.account.currentData()
        return int(value) if value is not None else None

    def amount(self) -> Decimal:
        return Decimal(str(self.payment_amount.value()))


class CategoryDialog(QDialog):
    """Dialog per creare o modificare una categoria."""

    def __init__(self, parent: QWidget, category: Optional[Category] = None) -> None:
        super().__init__(parent)
        self.category = category
        self.setWindowTitle("Modifica categoria" if category else "Nuova categoria")
        self.macro = QLineEdit()
        self.sotto = QLineEdit()
        self.attivo = QCheckBox("Categoria attiva")
        self.attivo.setChecked(True)
        self._build()
        if category:
            self._load_category(category)

    def _build(self) -> None:
        layout = QFormLayout(self)
        layout.addRow("Macro-categoria", self.macro)
        layout.addRow("Sotto-categoria", self.sotto)
        layout.addRow("", self.attivo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def accept(self) -> None:
        if not self.macro.text().strip():
            QMessageBox.warning(self, "Macro obbligatoria", "Inserisci la macro-categoria.")
            return
        if not self.sotto.text().strip():
            QMessageBox.warning(self, "Sotto-categoria obbligatoria", "Inserisci la sotto-categoria.")
            return
        super().accept()

    def to_category(self) -> Category:
        return Category(
            id=self.category.id if self.category else None,
            macro=self.macro.text().strip(),
            sotto=self.sotto.text().strip(),
            attivo=self.attivo.isChecked(),
        )

    def _load_category(self, category: Category) -> None:
        self.macro.setText(category.macro)
        self.sotto.setText(category.sotto)
        self.attivo.setChecked(category.attivo)


class AccountDialog(QDialog):
    """Dialog per creare o modificare un conto."""

    def __init__(self, parent: QWidget, account: Optional[Account] = None) -> None:
        super().__init__(parent)
        self.account = account
        self.setWindowTitle("Modifica conto" if account else "Nuovo conto")
        self.nome = QLineEdit()
        self.tipo = QComboBox()
        self.tipo.addItems(["conto corrente", "contanti", "carta", "agricolo", "investimento"])
        self.ambito = QComboBox()
        self.ambito.addItems(["personale", "agricolo"])
        self.includi_dashboard = QCheckBox("Mostra in dashboard")
        self.includi_dashboard.setChecked(True)
        self.iva_attiva = QCheckBox("Gestione IVA agricola")
        self.saldo = QDoubleSpinBox()
        self.saldo.setMaximum(1_000_000_000)
        self.saldo.setDecimals(2)
        self.note = QLineEdit()
        self._build()
        if account:
            self._load_account(account)

    def _build(self) -> None:
        layout = QFormLayout(self)
        layout.addRow("Nome", self.nome)
        layout.addRow("Tipo", self.tipo)
        layout.addRow("Ambito", self.ambito)
        layout.addRow("", self.includi_dashboard)
        layout.addRow("", self.iva_attiva)
        layout.addRow("Saldo iniziale", self.saldo)
        layout.addRow("Note", self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def to_account(self) -> Account:
        amount = Decimal(str(self.saldo.value()))
        return Account(
            id=self.account.id if self.account else None,
            nome=self.nome.text().strip(),
            tipo=self.tipo.currentText(),
            saldo_iniziale=amount,
            saldo_corrente=amount,
            note=self.note.text().strip(),
            ambito=self.ambito.currentText(),
            includi_dashboard=self.includi_dashboard.isChecked(),
            iva_attiva=self.iva_attiva.isChecked(),
        )

    def _load_account(self, account: Account) -> None:
        self.nome.setText(account.nome)
        self.tipo.setCurrentText(account.tipo)
        self.ambito.setCurrentText(account.ambito)
        self.includi_dashboard.setChecked(account.includi_dashboard)
        self.iva_attiva.setChecked(account.iva_attiva)
        self.saldo.setValue(float(account.saldo_corrente))
        self.note.setText(account.note)


class DebtDialog(QDialog):
    """Dialog per creare o modificare un debito."""

    def __init__(self, parent: QWidget, debt: Optional[Debt] = None) -> None:
        super().__init__(parent)
        self.debt = debt
        self.setWindowTitle("Modifica debito" if debt else "Nuovo debito")
        self.tipo_debito = QComboBox()
        self.tipo_debito.addItems(["debito", "mutuo", "finanziamento", "fido"])
        self.nome = QLineEdit()
        self.creditore = QLineEdit()
        self.capitale = QDoubleSpinBox()
        self.capitale.setMaximum(1_000_000_000)
        self.capitale.setDecimals(2)
        self.tasso = QDoubleSpinBox()
        self.tasso.setMaximum(100)
        self.tasso.setDecimals(3)
        self.modalita_rata = QComboBox()
        self.modalita_rata.addItems(["manuale", "automatica"])
        self.durata_mesi = QSpinBox()
        self.durata_mesi.setRange(1, 600)
        self.durata_mesi.setValue(60)
        self.rata = QDoubleSpinBox()
        self.rata.setMaximum(1_000_000_000)
        self.rata.setDecimals(2)
        self.frequenza = QComboBox()
        self.frequenza.addItems(["mensile", "trimestrale", "annuale"])
        self.limite_fido = QDoubleSpinBox()
        self.limite_fido.setMaximum(1_000_000_000)
        self.limite_fido.setDecimals(2)
        self.prossima_scadenza = QDateEdit()
        self.prossima_scadenza.setCalendarPopup(True)
        self.prossima_scadenza.setDate(QDate.currentDate())
        self.crea_scadenza = QCheckBox("Crea scadenza automatica")
        self.crea_scadenza.setChecked(True)
        self.ambito = QComboBox()
        self.ambito.addItems(["personale", "agricolo"])
        self.tipo_debito.currentTextChanged.connect(self._update_calculated_amount)
        self.modalita_rata.currentTextChanged.connect(self._update_calculated_amount)
        self.capitale.valueChanged.connect(self._update_calculated_amount)
        self.tasso.valueChanged.connect(self._update_calculated_amount)
        self.durata_mesi.valueChanged.connect(self._update_calculated_amount)
        self.frequenza.currentTextChanged.connect(self._update_calculated_amount)
        self._build()
        if debt:
            self._load_debt(debt)
        self._update_calculated_amount()

    def _build(self) -> None:
        layout = QFormLayout(self)
        layout.addRow("Tipo", self.tipo_debito)
        layout.addRow("Nome", self.nome)
        layout.addRow("Creditore", self.creditore)
        layout.addRow("Capitale residuo / fido usato", self.capitale)
        layout.addRow("Limite fido", self.limite_fido)
        layout.addRow("Tasso annuo %", self.tasso)
        layout.addRow("Modalita rata", self.modalita_rata)
        layout.addRow("Durata mesi", self.durata_mesi)
        layout.addRow("Rata / interessi stimati", self.rata)
        layout.addRow("Frequenza rata/interessi", self.frequenza)
        layout.addRow("Prossima scadenza", self.prossima_scadenza)
        layout.addRow("", self.crea_scadenza)
        layout.addRow("Ambito", self.ambito)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _update_calculated_amount(self) -> None:
        capitale = Decimal(str(self.capitale.value()))
        tasso = Decimal(str(self.tasso.value()))

        if self.tipo_debito.currentText() == "fido":
            amount = estimate_credit_line_interest(
                used_amount=capitale,
                annual_rate_percent=tasso,
                months=self._frequency_to_months(),
            )
            self.rata.setValue(float(amount))
            return

        if self.modalita_rata.currentText() == "automatica":
            amount = calculate_amortized_payment(
                principal=capitale,
                annual_rate_percent=tasso,
                duration_months=self.durata_mesi.value(),
            )
            self.rata.setValue(float(amount))

    def _frequency_to_months(self) -> int:
        if self.frequenza.currentText() == "trimestrale":
            return 3
        if self.frequenza.currentText() == "annuale":
            return 12
        return 1

    def to_debt(self) -> Debt:
        capitale = Decimal(str(self.capitale.value()))
        qdate = self.prossima_scadenza.date()
        return Debt(
            id=self.debt.id if self.debt else None,
            nome=self.nome.text().strip(),
            creditore=self.creditore.text().strip(),
            capitale_iniziale=capitale,
            capitale_residuo=capitale,
            tasso_annuo=Decimal(str(self.tasso.value())),
            rata=Decimal(str(self.rata.value())),
            frequenza=self.frequenza.currentText(),
            data_inizio=date.today(),
            data_fine_prevista=None,
            account_id=None,
            tipo_debito=self.tipo_debito.currentText(),
            modalita_rata=self.modalita_rata.currentText(),
            durata_mesi=self.durata_mesi.value(),
            limite_fido=Decimal(str(self.limite_fido.value()))
            if self.tipo_debito.currentText() == "fido"
            else None,
            frequenza_interessi=self.frequenza.currentText(),
            prossima_scadenza=date(qdate.year(), qdate.month(), qdate.day()),
            crea_scadenza_automatica=self.crea_scadenza.isChecked(),
            ambito=self.ambito.currentText(),
        )

    def _load_debt(self, debt: Debt) -> None:
        self.tipo_debito.setCurrentText(debt.tipo_debito)
        self.nome.setText(debt.nome)
        self.creditore.setText(debt.creditore)
        self.capitale.setValue(float(debt.capitale_residuo))
        self.limite_fido.setValue(float(debt.limite_fido or Decimal("0")))
        self.tasso.setValue(float(debt.tasso_annuo))
        self.modalita_rata.setCurrentText(debt.modalita_rata)
        self.durata_mesi.setValue(debt.durata_mesi or 60)
        self.rata.setValue(float(debt.rata))
        self.frequenza.setCurrentText(debt.frequenza_interessi if debt.tipo_debito == "fido" else debt.frequenza)
        if debt.prossima_scadenza:
            self.prossima_scadenza.setDate(
                QDate(debt.prossima_scadenza.year, debt.prossima_scadenza.month, debt.prossima_scadenza.day)
            )
        self.crea_scadenza.setChecked(debt.crea_scadenza_automatica)
        self.ambito.setCurrentText(debt.ambito)


class ScheduleDialog(QDialog):
    """Dialog per creare o modificare una scadenza."""

    def __init__(
        self,
        parent: QWidget,
        item: Optional[ScheduleItem] = None,
        accounts: Optional[list[Account]] = None,
        categories: Optional[list[Category]] = None,
    ) -> None:
        super().__init__(parent)
        self.item = item
        self.accounts = accounts or []
        self.categories = categories or []
        self.setWindowTitle("Modifica scadenza" if item else "Nuova scadenza")
        self.descrizione = QLineEdit()
        self.importo = QDoubleSpinBox()
        self.importo.setMaximum(1_000_000_000)
        self.importo.setDecimals(2)
        self.data = QDateEdit()
        self.data.setCalendarPopup(True)
        self.data.setDate(QDate.currentDate())
        self.priorita = QComboBox()
        self.priorita.addItems(["bassa", "media", "alta", "critica"])
        self.ricorrenza = QComboBox()
        self.ricorrenza.addItems(
            ["nessuna", "settimanale", "mensile", "trimestrale", "semestrale", "annuale"]
        )
        self.stato = QComboBox()
        self.stato.addItems(["aperta", "pagata", "annullata"])
        self.ambito = QComboBox()
        self.ambito.addItems(["personale", "agricolo"])
        self.account = QComboBox()
        self.account.addItem("Nessun conto", None)
        for account in self.accounts:
            self.account.addItem(f"{account.nome} ({account.ambito})", account.id)
        self.category = QComboBox()
        self.category.addItem("Nessuna categoria", None)
        for category in self.categories:
            self.category.addItem(f"{category.macro} / {category.sotto}", category.id)
        self.includi_dashboard = QCheckBox("Mostra in dashboard")
        self.includi_dashboard.setChecked(True)
        self.iva_aliquota = QDoubleSpinBox()
        self.iva_aliquota.setMaximum(100)
        self.iva_aliquota.setDecimals(2)
        self._build()
        if item:
            self._load_schedule(item)

    def _build(self) -> None:
        layout = QFormLayout(self)
        layout.addRow("Descrizione", self.descrizione)
        layout.addRow("Importo", self.importo)
        layout.addRow("Data scadenza", self.data)
        layout.addRow("Stato", self.stato)
        layout.addRow("Priorita", self.priorita)
        layout.addRow("Ricorrenza", self.ricorrenza)
        layout.addRow("Ambito", self.ambito)
        layout.addRow("Categoria", self.category)
        layout.addRow("Conto pagamento", self.account)
        layout.addRow("", self.includi_dashboard)
        layout.addRow("IVA %", self.iva_aliquota)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def to_schedule(self) -> ScheduleItem:
        qdate = self.data.date()
        amount = Decimal(str(self.importo.value()))
        iva_rate = Decimal(str(self.iva_aliquota.value()))
        imponibile = amount / (Decimal("1") + iva_rate / Decimal("100")) if iva_rate else amount
        iva_importo = amount - imponibile
        return ScheduleItem(
            id=self.item.id if self.item else None,
            descrizione=self.descrizione.text().strip(),
            importo=amount,
            data_scadenza=date(qdate.year(), qdate.month(), qdate.day()),
            stato=self.stato.currentText(),
            priorita=self.priorita.currentText(),
            category_id=self.category.currentData(),
            account_id=self.account.currentData(),
            ricorrenza=self.ricorrenza.currentText(),
            ambito=self.ambito.currentText(),
            includi_dashboard=self.includi_dashboard.isChecked(),
            imponibile=imponibile,
            iva_aliquota=iva_rate,
            iva_importo=iva_importo,
            generated_from_id=self.item.generated_from_id if self.item else None,
            generated_next_id=self.item.generated_next_id if self.item else None,
            payment_transaction_id=self.item.payment_transaction_id if self.item else None,
        )

    def _load_schedule(self, item: ScheduleItem) -> None:
        self.descrizione.setText(item.descrizione)
        self.importo.setValue(float(item.importo))
        self.data.setDate(QDate(item.data_scadenza.year, item.data_scadenza.month, item.data_scadenza.day))
        self.stato.setCurrentText(item.stato)
        self.priorita.setCurrentText(item.priorita)
        self.ricorrenza.setCurrentText(item.ricorrenza)
        self.ambito.setCurrentText(item.ambito)
        if item.category_id is not None:
            index = self.category.findData(item.category_id)
            if index >= 0:
                self.category.setCurrentIndex(index)
        if item.account_id is not None:
            index = self.account.findData(item.account_id)
            if index >= 0:
                self.account.setCurrentIndex(index)
        self.includi_dashboard.setChecked(item.includi_dashboard)
        self.iva_aliquota.setValue(float(item.iva_aliquota))
