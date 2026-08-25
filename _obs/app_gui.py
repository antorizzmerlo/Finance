"""Modulo enterprise per la gestione del bilancio personale e P.IVA Agricola.

Architettura a livelli: Presentation (PyQt5 Model/View), Service (QThread Async),
Data Access (Repository Pattern) e Database Management (SQLite context-managed).
"""

from __future__ import annotations

import calendar
import logging
import sqlite3
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from PyQt5.QtCore import QAbstractTableModel, QModelIndex, QObject, Qt, QThread, pyqtSignal, pyqtSlot
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

# Configurazione Logging Strutturato
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("FinanzeApp")

DB_FILE: str = "finanze.db"

MODERN_STYLE: str = """
QMainWindow { background-color: #1e1e2e; }
QTabWidget::pane { border: 1px solid #313244; background: #1e1e2e; border-radius: 4px; }
QTabBar::tab {
    background: #181825; color: #cdd6f4; padding: 10px 12px;
    border-top-left-radius: 4px; border-top-right-radius: 4px; margin-right: 2px;
}
QTabBar::tab:selected { background: #89b4fa; color: #11111b; font-weight: bold; }
QWidget { background-color: #1e1e2e; color: #cdd6f4; font-family: 'Segoe UI', Arial, sans-serif; font-size: 10pt; }
QPushButton {
    background-color: #89b4fa; color: #11111b; border: none;
    padding: 8px 16px; border-radius: 6px; font-weight: bold;
}
QPushButton:hover { background-color: #b4befe; }
QPushButton#btn_danger { background-color: #f38ba8; color: #11111b; }
QPushButton#btn_danger:hover { background-color: #eba0ac; }
QLineEdit, QComboBox {
    background-color: #313244; border: 1px solid #45475a;
    padding: 6px; border-radius: 4px; color: #cdd6f4;
}
QTableView {
    background-color: #181825; gridline-color: #313244; border: 1px solid #313244;
    border-radius: 4px; alternate-background-color: #1e1e2e;
}
QHeaderView::section { background-color: #313244; color: #cdd6f4; padding: 6px; border: none; font-weight: bold; }
"""

# ==============================================================================
# DATA TRANSFER OBJECTS (DTO / DATACLASSES)
# ==============================================================================


@dataclass(frozen=True)
class TransazionePersonale:
    """Rappresenta una transazione finanziaria personale."""

    id: Optional[int]
    data: str
    categoria: str
    tipo: str
    importo: float
    descrizione: str


@dataclass(frozen=True)
class TransazioneAgricola:
    """Rappresenta un movimento contabile per P.IVA Agricola."""

    id: Optional[int]
    data: str
    tipo_movimento: str
    categoria: str
    descrizione: str
    imponibile: float
    iva: float
    totale: float


@dataclass(frozen=True)
class Scadenza:
    """Rappresenta un impegno di pagamento futuro."""

    id: Optional[int]
    data_scadenza: str
    ambito: str
    descrizione: str
    importo: float
    stato: str = "DA PAGARE"


@dataclass(frozen=True)
class Fido:
    """Rappresenta una linea di credito/fido bancario."""

    id: Optional[int]
    nome_banca: str
    limite: float
    utilizzato: float
    tasso: float


@dataclass(frozen=True)
class Debito:
    """Rappresenta un mutuo o un finanziamento rateizzato."""

    id: Optional[int]
    nome: str
    ambito: str
    capitale: float
    interessi: float
    num_rate: int
    rata: float
    data_inizio: str


@dataclass(frozen=True)
class DashboardMetrics:
    """Contenitore per le metriche aggregate della Dashboard."""

    entrate_pers: float = 0.0
    uscite_pers: float = 0.0
    flusso_pers: float = 0.0
    ricavi_agri: float = 0.0
    costi_agri: float = 0.0
    utile_agri: float = 0.0
    diff_iva: float = 0.0
    tot_disponibile_fidi: float = 0.0
    tot_interessi_fidi: float = 0.0
    tot_debiti: float = 0.0
    spesa_1w: float = 0.0
    spesa_1m: float = 0.0
    spesa_1y: float = 0.0


# ==============================================================================
# HELPER UTILITIES
# ==============================================================================


def add_months(sourcedate: date, months: int) -> date:
    """Calcola in modo esatto l'aggiunta di mesi ad una data gestendo i limiti mensili."""
    month = sourcedate.month - 1 + months
    year = sourcedate.year + month // 12
    month = month % 12 + 1
    day = min(sourcedate.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


# ==============================================================================
# DATABASE MANAGER & REPOSITORY LAYER
# ==============================================================================


class DatabaseManager:
    """Gestore centralizzato e thread-safe del database SQLite."""

    def __init__(self, db_path: str = DB_FILE) -> None:
        self.db_path = db_path
        self._init_db()

    def get_connection(self) -> sqlite3.Connection:
        """Restituisce una nuova connessione al database per il thread corrente."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        """Crea la struttura delle tabelle se non esistente ed esegue migrazioni."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS conti (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    nome TEXT, tipo TEXT, saldo_iniziale REAL
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS transazioni_personali (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    data TEXT, categoria TEXT, tipo TEXT, importo REAL, descrizione TEXT
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS transazioni_agricole (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    data TEXT, tipo_movimento TEXT, categoria TEXT, descrizione TEXT, 
                    imponibile REAL, iva REAL, totale REAL
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS scadenze (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    data_scadenza TEXT, ambito TEXT, descrizione TEXT, importo REAL, 
                    stato TEXT DEFAULT 'DA PAGARE'
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS fidi (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    nome_banca TEXT, limite REAL, utilizzato REAL, tasso REAL DEFAULT 0.0
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS debiti (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    nome TEXT, ambito TEXT, capitale REAL, interessi REAL, 
                    num_rate INTEGER, rata REAL, data_inizio TEXT
                )
            """)
            try:
                cursor.execute("ALTER TABLE fidi ADD COLUMN tasso REAL DEFAULT 0.0")
            except sqlite3.OperationalError:
                pass
            conn.commit()
            logger.info("Database inizializzato con successo.")


class FinanceRepository:
    """Repository Pattern per l'accesso e la persistenza dei dati finanziari."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db_mgr = db_manager

    def add_personale(self, t: TransazionePersonale) -> None:
        with self.db_mgr.get_connection() as conn:
            query = """
                INSERT INTO transazioni_personali (data, categoria, tipo, importo, descrizione)
                VALUES (?, ?, ?, ?, ?)
            """
            conn.execute(query, (t.data, t.categoria, t.tipo, t.importo, t.descrizione))

    def delete_personale(self, item_id: int) -> None:
        with self.db_mgr.get_connection() as conn:
            conn.execute("DELETE FROM transazioni_personali WHERE id = ?", (item_id,))

    def get_personale_all(self) -> List[TransazionePersonale]:
        with self.db_mgr.get_connection() as conn:
            query = (
                "SELECT id, data, categoria, tipo, importo, descrizione "
                "FROM transazioni_personali ORDER BY data DESC"
            )
            cur = conn.execute(query)
            return [TransazionePersonale(**dict(row)) for row in cur.fetchall()]

    def add_agricolo(self, t: TransazioneAgricola) -> None:
        with self.db_mgr.get_connection() as conn:
            query = """
                INSERT INTO transazioni_agricole (data, tipo_movimento, categoria, descrizione, imponibile, iva, totale)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """
            conn.execute(query, (t.data, t.tipo_movimento, t.categoria, t.descrizione, t.imponibile, t.iva, t.totale))

    def delete_agricolo(self, item_id: int) -> None:
        with self.db_mgr.get_connection() as conn:
            conn.execute("DELETE FROM transazioni_agricole WHERE id = ?", (item_id,))

    def get_agricolo_all(self) -> List[TransazioneAgricola]:
        with self.db_mgr.get_connection() as conn:
            query = """
                SELECT id, data, tipo_movimento, categoria, descrizione, imponibile, iva, totale
                FROM transazioni_agricole ORDER BY data DESC
            """
            cur = conn.execute(query)
            return [TransazioneAgricola(**dict(row)) for row in cur.fetchall()]

    def add_scadenza(self, s: Scadenza) -> None:
        with self.db_mgr.get_connection() as conn:
            conn.execute(
                "INSERT INTO scadenze (data_scadenza, ambito, descrizione, importo, stato) VALUES (?, ?, ?, ?, ?)",
                (s.data_scadenza, s.ambito, s.descrizione, s.importo, s.stato),
            )

    def mark_scadenza_pagata(self, item_id: int) -> None:
        with self.db_mgr.get_connection() as conn:
            conn.execute("UPDATE scadenze SET stato = 'PAGATO' WHERE id = ?", (item_id,))

    def delete_scadenza(self, item_id: int) -> None:
        with self.db_mgr.get_connection() as conn:
            conn.execute("DELETE FROM scadenze WHERE id = ?", (item_id,))

    def get_scadenze_all(self) -> List[Scadenza]:
        with self.db_mgr.get_connection() as conn:
            query = (
                "SELECT id, data_scadenza, ambito, descrizione, importo, stato "
                "FROM scadenze ORDER BY data_scadenza ASC"
            )
            cur = conn.execute(query)
            return [Scadenza(**dict(row)) for row in cur.fetchall()]

    def add_fido(self, f: Fido) -> None:
        with self.db_mgr.get_connection() as conn:
            conn.execute(
                "INSERT INTO fidi (nome_banca, limite, utilizzato, tasso) VALUES (?, ?, ?, ?)",
                (f.nome_banca, f.limite, f.utilizzato, f.tasso),
            )

    def delete_fido(self, item_id: int) -> None:
        with self.db_mgr.get_connection() as conn:
            conn.execute("DELETE FROM fidi WHERE id = ?", (item_id,))

    def get_fidi_all(self) -> List[Fido]:
        with self.db_mgr.get_connection() as conn:
            cur = conn.execute("SELECT id, nome_banca, limite, utilizzato, COALESCE(tasso, 0.0) as tasso FROM fidi")
            return [Fido(**dict(row)) for row in cur.fetchall()]

    def add_debito_and_generate_scadenze(self, d: Debito) -> None:
        """Registra transattivamente un debito e le scadenze mensili correlate."""
        with self.db_mgr.get_connection() as conn:
            cur = conn.cursor()
            query_debito = """
                INSERT INTO debiti (nome, ambito, capitale, interessi, num_rate, rata, data_inizio)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """
            cur.execute(query_debito, (d.nome, d.ambito, d.capitale, d.interessi, d.num_rate, d.rata, d.data_inizio))

            d_corrente = datetime.strptime(d.data_inizio, "%Y-%m-%d").date()
            query_scadenza = """
                INSERT INTO scadenze (data_scadenza, ambito, descrizione, importo, stato)
                VALUES (?, ?, ?, ?, 'DA PAGARE')
            """
            for i in range(d.num_rate):
                desc_rata = f"Rata {i+1}/{d.num_rate} - {d.nome}"
                cur.execute(query_scadenza, (d_corrente.strftime("%Y-%m-%d"), d.ambito, desc_rata, d.rata))
                d_corrente = add_months(d_corrente, 1)

    def delete_debito(self, item_id: int) -> None:
        with self.db_mgr.get_connection() as conn:
            conn.execute("DELETE FROM debiti WHERE id = ?", (item_id,))

    def get_debiti_all(self) -> List[Debito]:
        with self.db_mgr.get_connection() as conn:
            cur = conn.execute("SELECT id, nome, ambito, capitale, interessi, num_rate, rata, data_inizio FROM debiti")
            return [Debito(**dict(row)) for row in cur.fetchall()]

    def get_dashboard_metrics(self) -> DashboardMetrics:
        """Calcola e restituisce tutte le metriche finanziarie per la Dashboard."""
        with self.db_mgr.get_connection() as conn:
            # Personale
            cur = conn.execute("SELECT tipo, SUM(importo) as tot FROM transazioni_personali GROUP BY tipo")
            p_movs = {row["tipo"]: row["tot"] for row in cur.fetchall()}
            e_pers = p_movs.get("entrata", 0.0) or 0.0
            u_pers = p_movs.get("uscita", 0.0) or 0.0

            # Agricolo
            query_agri = """
                SELECT tipo_movimento, SUM(totale) as tot, SUM(iva) as tot_iva
                FROM transazioni_agricole GROUP BY tipo_movimento
            """
            cur = conn.execute(query_agri)
            agri_data = {row["tipo_movimento"]: row for row in cur.fetchall()}
            ric_agri = agri_data.get("ricavo", {"tot": 0.0, "tot_iva": 0.0})
            cos_agri = agri_data.get("costo", {"tot": 0.0, "tot_iva": 0.0})

            # Fidi
            query_fidi = """
                SELECT SUM(limite) as lim, SUM(utilizzato) as util,
                       SUM(utilizzato * COALESCE(tasso, 0.0) / 100.0) as int_fidi
                FROM fidi
            """
            cur = conn.execute(query_fidi)
            fido_res = cur.fetchone()
            lim_fidi = fido_res["lim"] if fido_res and fido_res["lim"] is not None else 0.0
            util_fidi = fido_res["util"] if fido_res and fido_res["util"] is not None else 0.0
            int_fidi = fido_res["int_fidi"] if fido_res and fido_res["int_fidi"] is not None else 0.0

            # Debiti
            cur = conn.execute("SELECT SUM(capitale + interessi) as tot FROM debiti")
            deb_res = cur.fetchone()
            tot_deb = deb_res["tot"] if deb_res and deb_res["tot"] is not None else 0.0

            # Previsioni Scadenze
            oggi = date.today()
            lim_1w, lim_1m, lim_1y = oggi + timedelta(days=7), oggi + timedelta(days=30), oggi + timedelta(days=365)
            cur = conn.execute("SELECT data_scadenza, importo FROM scadenze WHERE stato = 'DA PAGARE'")

            s_1w = s_1m = s_1y = 0.0
            for row in cur.fetchall():
                try:
                    d_scad = datetime.strptime(row["data_scadenza"], "%Y-%m-%d").date()
                    imp = row["importo"]
                    if oggi <= d_scad <= lim_1y:
                        s_1y += imp
                        if oggi <= d_scad <= lim_1m:
                            s_1m += imp
                            if oggi <= d_scad <= lim_1w:
                                s_1w += imp
                except ValueError:
                    continue

            return DashboardMetrics(
                entrate_pers=e_pers,
                uscite_pers=u_pers,
                flusso_pers=e_pers - u_pers,
                ricavi_agri=ric_agri["tot"] or 0.0,
                costi_agri=cos_agri["tot"] or 0.0,
                utile_agri=(ric_agri["tot"] or 0.0) - (cos_agri["tot"] or 0.0),
                diff_iva=(ric_agri["tot_iva"] or 0.0) - (cos_agri["tot_iva"] or 0.0),
                tot_disponibile_fidi=lim_fidi - util_fidi,
                tot_interessi_fidi=int_fidi,
                tot_debiti=tot_deb,
                spesa_1w=s_1w,
                spesa_1m=s_1m,
                spesa_1y=s_1y,
            )


# ==============================================================================
# QT ABSTRACT TABLE MODELS
# ==============================================================================


class GenericTableModel(QAbstractTableModel):
    """Modello generico ad alte prestazioni per la visualizzazione di dataclass in QTableView."""

    def __init__(self, headers: List[str], getters: List[Any]) -> None:
        super().__init__()
        self._headers = headers
        self._getters = getters
        self._data: List[Any] = []

    def rowCount(self, parent: Optional[QModelIndex] = None) -> int:
        return len(self._data)

    def columnCount(self, parent: Optional[QModelIndex] = None) -> int:
        return len(self._headers)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:  # type: ignore[attr-defined]
        if not index.isValid() or not (0 <= index.row() < len(self._data)):
            return None

        if role == Qt.DisplayRole:  # type: ignore[attr-defined]
            item = self._data[index.row()]
            getter = self._getters[index.column()]
            val = getter(item)
            return val

        if role == Qt.TextAlignmentRole:  # type: ignore[attr-defined]
            return Qt.AlignLeft | Qt.AlignVCenter  # type: ignore[attr-defined]

        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole) -> Any:  # type: ignore[attr-defined]
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:  # type: ignore[attr-defined]
            return self._headers[section]
        return None

    def set_data(self, new_data: List[Any]) -> None:
        self.beginResetModel()
        self._data = new_data
        self.endResetModel()

    def get_row(self, row_idx: int) -> Optional[Any]:
        if 0 <= row_idx < len(self._data):
            return self._data[row_idx]
        return None


# ==============================================================================
# ASYNCHRONOUS WORKER THREAD (QT CONCURRENCY)
# ==============================================================================


class DataLoaderWorker(QObject):
    """Worker Object eseguito su QThread separato per operazioni DB asincrone."""

    data_loaded = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def __init__(self, repository: FinanceRepository) -> None:
        super().__init__()
        self.repo = repository

    @pyqtSlot()
    def fetch_all_data(self) -> None:
        """Legge tutti i dati dal DB senza bloccare il main GUI thread."""
        try:
            payload = {
                "metrics": self.repo.get_dashboard_metrics(),
                "personale": self.repo.get_personale_all(),
                "agricolo": self.repo.get_agricolo_all(),
                "scadenze": self.repo.get_scadenze_all(),
                "fidi": self.repo.get_fidi_all(),
                "debiti": self.repo.get_debiti_all(),
            }
            self.data_loaded.emit(payload)
        except Exception as ex:
            logger.exception("Errore durante il caricamento asincrono dei dati.")
            self.error_occurred.emit(str(ex))


# ==============================================================================
# PRESENTATION LAYER (GUI COMPONENTS)
# ==============================================================================


class MetricCard(QFrame):
    """Card grafica per visualizzare i KPI nella Dashboard."""

    def __init__(self, title: str, value_str: str, color: str = "#89b4fa") -> None:
        super().__init__()
        self.setStyleSheet(f"""
            QFrame {{
                background-color: #313244;
                border-radius: 8px;
                border-left: 5px solid {color};
                padding: 10px;
            }}
        """)
        layout = QVBoxLayout()
        lbl_title = QLabel(title.upper())
        lbl_title.setStyleSheet("color: #a6adc8; font-size: 8pt; font-weight: bold; background: transparent;")

        self.lbl_value = QLabel(value_str)
        self.lbl_value.setStyleSheet(f"color: {color}; font-size: 13pt; font-weight: bold; background: transparent;")

        layout.addWidget(lbl_title)
        layout.addWidget(self.lbl_value)
        self.setLayout(layout)

    def set_value(self, val: str) -> None:
        self.lbl_value.setText(val)


class FinanzeApp(QMainWindow):
    """Finestra principale dell'applicazione con supporto Model/View e Async Worker."""

    request_data_refresh = pyqtSignal()

    def __init__(self, repository: FinanceRepository) -> None:
        super().__init__()
        self.repo = repository
        self.setWindowTitle("Gestionale Finanziario Pro - Clean Architecture Enterprise")
        self.resize(1280, 850)

        self._init_models()
        self._init_thread()
        self._init_ui()

        self.trigger_async_refresh()

    def _init_models(self) -> None:
        """Inizializza i modelli `QAbstractTableModel` disaccoppiati."""
        self.model_personale = GenericTableModel(
            ["Data", "Categoria", "Tipo", "Importo", "Descrizione"],
            [
                lambda x: x.data,
                lambda x: x.categoria,
                lambda x: x.tipo,
                lambda x: f"€ {x.importo:,.2f}",
                lambda x: x.descrizione,
            ],
        )
        self.model_agricolo = GenericTableModel(
            ["Data", "Tipo", "Categoria", "Descrizione", "Imponibile", "IVA", "Totale"],
            [
                lambda x: x.data,
                lambda x: x.tipo_movimento,
                lambda x: x.categoria,
                lambda x: x.descrizione,
                lambda x: f"€ {x.imponibile:,.2f}",
                lambda x: f"€ {x.iva:,.2f}",
                lambda x: f"€ {x.totale:,.2f}",
            ],
        )
        self.model_scadenze = GenericTableModel(
            ["Data Scadenza", "Ambito", "Descrizione", "Importo", "Stato"],
            [
                lambda x: x.data_scadenza,
                lambda x: x.ambito,
                lambda x: x.descrizione,
                lambda x: f"€ {x.importo:,.2f}",
                lambda x: x.stato,
            ],
        )
        self.model_fidi = GenericTableModel(
            ["Banca", "Limite", "Utilizzato", "Disponibile", "Tasso Passivo (%)"],
            [
                lambda x: x.nome_banca,
                lambda x: f"€ {x.limite:,.2f}",
                lambda x: f"€ {x.utilizzato:,.2f}",
                lambda x: f"€ {(x.limite - x.utilizzato):,.2f}",
                lambda x: f"{x.tasso:.2f}%",
            ],
        )
        self.model_debiti = GenericTableModel(
            ["Nome", "Ambito", "Capitale", "Interessi", "Rate", "Rata Mensile", "Totale Debito", "Data Inizio"],
            [
                lambda x: x.nome,
                lambda x: x.ambito,
                lambda x: f"€ {x.capitale:,.2f}",
                lambda x: f"€ {x.interessi:,.2f}",
                lambda x: str(x.num_rate),
                lambda x: f"€ {x.rata:,.2f}",
                lambda x: f"€ {(x.capitale + x.interessi):,.2f}",
                lambda x: x.data_inizio,
            ],
        )

    def _init_thread(self) -> None:
        """Inizializza l'infrastruttura di connettività asincrona `QThread`."""
        self.worker_thread = QThread()
        self.worker = DataLoaderWorker(self.repo)
        self.worker.moveToThread(self.worker_thread)

        self.request_data_refresh.connect(self.worker.fetch_all_data)
        self.worker.data_loaded.connect(self.on_data_loaded)
        self.worker.error_occurred.connect(self.on_worker_error)

        self.worker_thread.start()

    def _init_ui(self) -> None:
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        self.tab_dashboard = QWidget()
        self.tab_personale = QWidget()
        self.tab_agricolo = QWidget()
        self.tab_scadenze = QWidget()
        self.tab_fidi = QWidget()
        self.tab_debiti = QWidget()

        self.tabs.addTab(self.tab_dashboard, "📊 Dashboard")
        self.tabs.addTab(self.tab_personale, "👤 Personale")
        self.tabs.addTab(self.tab_agricolo, "🌾 P.IVA Agricola")
        self.tabs.addTab(self.tab_scadenze, "⏰ Scadenze")
        self.tabs.addTab(self.tab_fidi, "💳 Fidi & Interessi")
        self.tabs.addTab(self.tab_debiti, "📉 Mutui & Debiti")

        self._build_dashboard_tab()
        self._build_personale_tab()
        self._build_agricolo_tab()
        self._build_scadenze_tab()
        self._build_fidi_tab()
        self._build_debiti_tab()

    def trigger_async_refresh(self) -> None:
        """Invia il segnale per l'aggiornamento asincrono dei dati sul worker thread."""
        self.request_data_refresh.emit()

    @pyqtSlot(dict)
    def on_data_loaded(self, payload: Dict[str, Any]) -> None:
        """Slot eseguito al completamento della lettura asincrona dal DB."""
        metrics: DashboardMetrics = payload["metrics"]
        self.card_p_entrate.set_value(f"€ {metrics.entrate_pers:,.2f}")
        self.card_p_uscite.set_value(f"€ {metrics.uscite_pers:,.2f}")
        self.card_p_netto.set_value(f"€ {metrics.flusso_pers:,.2f}")
        self.card_a_ricavi.set_value(f"€ {metrics.ricavi_agri:,.2f}")
        self.card_a_costi.set_value(f"€ {metrics.costi_agri:,.2f}")
        self.card_a_utile.set_value(f"€ {metrics.utile_agri:,.2f}")
        st_iva = "(A Debito)" if metrics.diff_iva > 0 else "(A Credito)"
        self.card_a_iva.set_value(f"€ {metrics.diff_iva:,.2f} {st_iva}")
        self.card_fido_disp.set_value(f"€ {metrics.tot_disponibile_fidi:,.2f}")
        self.card_interessi_fido.set_value(f"€ {metrics.tot_interessi_fidi:,.2f}")
        self.card_debiti_tot.set_value(f"€ {metrics.tot_debiti:,.2f}")
        self.card_prev_1w.set_value(f"€ {metrics.spesa_1w:,.2f}")
        self.card_prev_1m.set_value(f"€ {metrics.spesa_1m:,.2f}")
        self.card_prev_1y.set_value(f"€ {metrics.spesa_1y:,.2f}")

        self.model_personale.set_data(payload["personale"])
        self.model_agricolo.set_data(payload["agricolo"])
        self.model_scadenze.set_data(payload["scadenze"])
        self.model_fidi.set_data(payload["fidi"])
        self.model_debiti.set_data(payload["debiti"])

    @pyqtSlot(str)
    def on_worker_error(self, err_msg: str) -> None:
        QMessageBox.critical(self, "Errore Database", f"Si è verificato un errore durante la lettura dati:\n{err_msg}")

    # --- TAB BUILDERS & ACTIONS ---

    def _create_table_view(self, model: QAbstractTableModel) -> QTableView:
        view = QTableView()
        view.setModel(model)
        view.setSelectionBehavior(QTableView.SelectRows)
        view.setSelectionMode(QTableView.SingleSelection)
        view.setAlternatingRowColors(True)
        header = view.horizontalHeader()
        if header is not None:
            header.setSectionResizeMode(QHeaderView.Stretch)
        return view

    def _build_dashboard_tab(self) -> None:
        layout = QVBoxLayout()
        title = QLabel("PANORAMICA FINANZIARIA GENERALE")
        title.setStyleSheet("font-size: 14pt; font-weight: bold; color: #fab387; margin-bottom: 5px;")
        layout.addWidget(title)

        grid = QGridLayout()
        self.card_p_entrate = MetricCard("Entrate Personali", "€ 0,00", "#a6e3a1")
        self.card_p_uscite = MetricCard("Uscite Personali", "€ 0,00", "#f38ba8")
        self.card_p_netto = MetricCard("Flusso Personale Netto", "€ 0,00", "#89b4fa")
        self.card_a_ricavi = MetricCard("Ricavi Agricoli", "€ 0,00", "#a6e3a1")
        self.card_a_costi = MetricCard("Costi Agricoli", "€ 0,00", "#f38ba8")
        self.card_a_utile = MetricCard("Utile di Cassa Agricolo", "€ 0,00", "#fab387")
        self.card_a_iva = MetricCard("Posizione IVA", "€ 0,00", "#cba6f7")
        self.card_fido_disp = MetricCard("Fido Disponibile Residuo", "€ 0,00", "#89b4fa")
        self.card_interessi_fido = MetricCard("Interessi Passivi Fidi (Stima Annua)", "€ 0,00", "#f38ba8")
        self.card_debiti_tot = MetricCard("Totale Debiti (Capitale + Interessi)", "€ 0,00", "#fab387")
        self.card_prev_1w = MetricCard("Spesa Prevista (1 Settimana)", "€ 0,00", "#f9e2af")
        self.card_prev_1m = MetricCard("Spesa Prevista (1 Mese)", "€ 0,00", "#fab387")
        self.card_prev_1y = MetricCard("Spesa Prevista (1 Anno)", "€ 0,00", "#f38ba8")

        grid.addWidget(self.card_p_entrate, 0, 0)
        grid.addWidget(self.card_p_uscite, 0, 1)
        grid.addWidget(self.card_p_netto, 0, 2)
        grid.addWidget(self.card_a_ricavi, 1, 0)
        grid.addWidget(self.card_a_costi, 1, 1)
        grid.addWidget(self.card_a_utile, 1, 2)
        grid.addWidget(self.card_a_iva, 2, 0, 1, 3)
        grid.addWidget(self.card_fido_disp, 3, 0)
        grid.addWidget(self.card_interessi_fido, 3, 1)
        grid.addWidget(self.card_debiti_tot, 3, 2)
        grid.addWidget(self.card_prev_1w, 4, 0)
        grid.addWidget(self.card_prev_1m, 4, 1)
        grid.addWidget(self.card_prev_1y, 4, 2)

        layout.addLayout(grid)
        btn_aggiorna = QPushButton("Aggiorna Dashboard")
        btn_aggiorna.clicked.connect(self.trigger_async_refresh)
        layout.addWidget(btn_aggiorna)
        self.tab_dashboard.setLayout(layout)

    def _build_personale_tab(self) -> None:
        layout = QVBoxLayout()
        form = QFormLayout()
        self.p_data = QLineEdit(date.today().strftime("%Y-%m-%d"))
        self.p_cat = QComboBox()
        self.p_cat.addItems([
            "Casa", "Alimentari/Spesa", "Trasporti/Auto", "Salute", "Svago",
            "Risparmio", "Debiti", "Mutui", "Multe", "Finanziamenti", "Fidi",
            "Interessi Mutui", "Altro",
        ])
        self.p_tipo = QComboBox()
        self.p_tipo.addItems(["uscita", "entrata"])
        self.p_importo = QLineEdit()
        self.p_desc = QLineEdit()

        form.addRow("Data (AAAA-MM-GG):", self.p_data)
        form.addRow("Categoria:", self.p_cat)
        form.addRow("Tipo:", self.p_tipo)
        form.addRow("Importo (€):", self.p_importo)
        form.addRow("Descrizione:", self.p_desc)

        btn_salva = QPushButton("Registra Movimento Personale")
        btn_salva.clicked.connect(self.action_salva_personale)
        btn_elimina = QPushButton("Elimina Selezionato")
        btn_elimina.setObjectName("btn_danger")
        btn_elimina.clicked.connect(self.action_elimina_personale)

        self.view_personale = self._create_table_view(self.model_personale)

        layout.addLayout(form)
        layout.addWidget(btn_salva)
        layout.addWidget(QLabel("Storico Movimenti Personali:"))
        layout.addWidget(self.view_personale)
        layout.addWidget(btn_elimina)
        self.tab_personale.setLayout(layout)

    def action_salva_personale(self) -> None:
        try:
            imp = float(self.p_importo.text())
            trans = TransazionePersonale(
                id=None,
                data=self.p_data.text(),
                categoria=self.p_cat.currentText(),
                tipo=self.p_tipo.currentText(),
                importo=imp,
                descrizione=self.p_desc.text(),
            )
            self.repo.add_personale(trans)
            self.p_importo.clear()
            self.p_desc.clear()
            self.trigger_async_refresh()
        except ValueError:
            QMessageBox.warning(self, "Errore Input", "L'importo inserito non è valido.")

    def action_elimina_personale(self) -> None:
        idx = self.view_personale.currentIndex()
        if idx.isValid():
            item: Optional[TransazionePersonale] = self.model_personale.get_row(idx.row())
            if item and item.id is not None:
                self.repo.delete_personale(item.id)
                self.trigger_async_refresh()

    def _build_agricolo_tab(self) -> None:
        layout = QVBoxLayout()
        form = QFormLayout()
        self.a_data = QLineEdit(date.today().strftime("%Y-%m-%d"))
        self.a_tipo = QComboBox()
        self.a_tipo.addItems(["costo", "ricavo"])
        self.a_cat = QLineEdit()
        self.a_desc = QLineEdit()
        self.a_imponibile = QLineEdit()
        self.a_iva = QLineEdit()

        form.addRow("Data (AAAA-MM-GG):", self.a_data)
        form.addRow("Tipo Movimento:", self.a_tipo)
        form.addRow("Categoria:", self.a_cat)
        form.addRow("Descrizione:", self.a_desc)
        form.addRow("Imponibile (€):", self.a_imponibile)
        form.addRow("IVA (€):", self.a_iva)

        btn_salva = QPushButton("Registra Movimento Agricolo")
        btn_salva.clicked.connect(self.action_salva_agricolo)
        btn_elimina = QPushButton("Elimina Selezionato")
        btn_elimina.setObjectName("btn_danger")
        btn_elimina.clicked.connect(self.action_elimina_agricolo)

        self.view_agricolo = self._create_table_view(self.model_agricolo)

        layout.addLayout(form)
        layout.addWidget(btn_salva)
        layout.addWidget(QLabel("Registro P.IVA Agricola:"))
        layout.addWidget(self.view_agricolo)
        layout.addWidget(btn_elimina)
        self.tab_agricolo.setLayout(layout)

    def action_salva_agricolo(self) -> None:
        try:
            imp = float(self.a_imponibile.text())
            iva = float(self.a_iva.text())
            trans = TransazioneAgricola(
                id=None,
                data=self.a_data.text(),
                tipo_movimento=self.a_tipo.currentText(),
                categoria=self.a_cat.text(),
                descrizione=self.a_desc.text(),
                imponibile=imp,
                iva=iva,
                totale=imp + iva,
            )
            self.repo.add_agricolo(trans)
            self.a_imponibile.clear()
            self.a_iva.clear()
            self.trigger_async_refresh()
        except ValueError:
            QMessageBox.warning(self, "Errore Input", "Imponibile e IVA devono essere valori numerici.")

    def action_elimina_agricolo(self) -> None:
        idx = self.view_agricolo.currentIndex()
        if idx.isValid():
            item: Optional[TransazioneAgricola] = self.model_agricolo.get_row(idx.row())
            if item and item.id is not None:
                self.repo.delete_agricolo(item.id)
                self.trigger_async_refresh()

    def _build_scadenze_tab(self) -> None:
        layout = QVBoxLayout()
        form = QFormLayout()
        self.s_data = QLineEdit((date.today() + timedelta(days=7)).strftime("%Y-%m-%d"))
        self.s_ambito = QComboBox()
        self.s_ambito.addItems(["personale", "agricolo"])
        self.s_desc = QLineEdit()
        self.s_importo = QLineEdit()

        form.addRow("Data Scadenza (AAAA-MM-GG):", self.s_data)
        form.addRow("Ambito:", self.s_ambito)
        form.addRow("Descrizione:", self.s_desc)
        form.addRow("Importo (€):", self.s_importo)

        btn_salva = QPushButton("Aggiungi Scadenza")
        btn_salva.clicked.connect(self.action_salva_scadenza)
        btn_paga = QPushButton("Segna come PAGATA")
        btn_paga.clicked.connect(self.action_segna_pagata)
        btn_elimina = QPushButton("Elimina Scadenza")
        btn_elimina.setObjectName("btn_danger")
        btn_elimina.clicked.connect(self.action_elimina_scadenza)

        self.view_scadenze = self._create_table_view(self.model_scadenze)

        layout.addLayout(form)
        layout.addWidget(btn_salva)
        layout.addWidget(btn_paga)
        layout.addWidget(QLabel("Elenco Scadenze:"))
        layout.addWidget(self.view_scadenze)
        layout.addWidget(btn_elimina)
        self.tab_scadenze.setLayout(layout)

    def action_salva_scadenza(self) -> None:
        try:
            imp = float(self.s_importo.text())
            scad = Scadenza(
                id=None,
                data_scadenza=self.s_data.text(),
                ambito=self.s_ambito.currentText(),
                descrizione=self.s_desc.text(),
                importo=imp,
            )
            self.repo.add_scadenza(scad)
            self.s_importo.clear()
            self.s_desc.clear()
            self.trigger_async_refresh()
        except ValueError:
            QMessageBox.warning(self, "Errore Input", "L'importo della scadenza non è valido.")

    def action_segna_pagata(self) -> None:
        idx = self.view_scadenze.currentIndex()
        if idx.isValid():
            item: Optional[Scadenza] = self.model_scadenze.get_row(idx.row())
            if item and item.id is not None:
                self.repo.mark_scadenza_pagata(item.id)
                self.trigger_async_refresh()

    def action_elimina_scadenza(self) -> None:
        idx = self.view_scadenze.currentIndex()
        if idx.isValid():
            item: Optional[Scadenza] = self.model_scadenze.get_row(idx.row())
            if item and item.id is not None:
                self.repo.delete_scadenza(item.id)
                self.trigger_async_refresh()

    def _build_fidi_tab(self) -> None:
        layout = QVBoxLayout()
        form = QFormLayout()
        self.f_nome = QLineEdit()
        self.f_limite = QLineEdit()
        self.f_utilizzato = QLineEdit()
        self.f_tasso = QLineEdit()

        form.addRow("Nome Banca / Conto:", self.f_nome)
        form.addRow("Limite Totale Fido (€):", self.f_limite)
        form.addRow("Importo Utilizzato (€):", self.f_utilizzato)
        form.addRow("Tasso Passivo Annuo (%):", self.f_tasso)

        btn_salva = QPushButton("Registra / Aggiorna Fido")
        btn_salva.clicked.connect(self.action_salva_fido)
        btn_elimina = QPushButton("Elimina Fido Selezionato")
        btn_elimina.setObjectName("btn_danger")
        btn_elimina.clicked.connect(self.action_elimina_fido)

        self.view_fidi = self._create_table_view(self.model_fidi)

        layout.addLayout(form)
        layout.addWidget(btn_salva)
        layout.addWidget(QLabel("Elenco Fidi & Interessi Passivi:"))
        layout.addWidget(self.view_fidi)
        layout.addWidget(btn_elimina)
        self.tab_fidi.setLayout(layout)

    def action_salva_fido(self) -> None:
        try:
            fido = Fido(
                id=None,
                nome_banca=self.f_nome.text(),
                limite=float(self.f_limite.text()),
                utilizzato=float(self.f_utilizzato.text()),
                tasso=float(self.f_tasso.text() or 0.0),
            )
            self.repo.add_fido(fido)
            self.f_nome.clear()
            self.f_limite.clear()
            self.f_utilizzato.clear()
            self.f_tasso.clear()
            self.trigger_async_refresh()
        except ValueError:
            QMessageBox.warning(self, "Errore Input", "Controlla i valori numerici inseriti per il fido.")

    def action_elimina_fido(self) -> None:
        idx = self.view_fidi.currentIndex()
        if idx.isValid():
            item: Optional[Fido] = self.model_fidi.get_row(idx.row())
            if item and item.id is not None:
                self.repo.delete_fido(item.id)
                self.trigger_async_refresh()

    def _build_debiti_tab(self) -> None:
        layout = QVBoxLayout()
        form = QFormLayout()
        self.d_nome = QLineEdit()
        self.d_ambito = QComboBox()
        self.d_ambito.addItems(["personale", "agricolo"])
        self.d_capitale = QLineEdit()
        self.d_interessi = QLineEdit()
        self.d_rate = QLineEdit()
        self.d_rata_custom = QLineEdit()
        self.d_data = QLineEdit(date.today().strftime("%Y-%m-%d"))

        form.addRow("Nome Debito / Mutuo:", self.d_nome)
        form.addRow("Ambito:", self.d_ambito)
        form.addRow("Capitale Iniziale (€):", self.d_capitale)
        form.addRow("Interessi Totali (€):", self.d_interessi)
        form.addRow("Numero di Rate:", self.d_rate)
        form.addRow("Rata Mensile (€) [Auto se vuoto]:", self.d_rata_custom)
        form.addRow("Data Prima Rata (AAAA-MM-GG):", self.d_data)

        btn_salva = QPushButton("Registra Debito e Genera Scadenze")
        btn_salva.clicked.connect(self.action_salva_debito)
        btn_elimina = QPushButton("Elimina Debito Selezionato")
        btn_elimina.setObjectName("btn_danger")
        btn_elimina.clicked.connect(self.action_elimina_debito)

        self.view_debiti = self._create_table_view(self.model_debiti)

        layout.addLayout(form)
        layout.addWidget(btn_salva)
        layout.addWidget(QLabel("Elenco Debiti, Mutui & Interessi Attivi:"))
        layout.addWidget(self.view_debiti)
        layout.addWidget(btn_elimina)
        self.tab_debiti.setLayout(layout)

    def action_salva_debito(self) -> None:
        try:
            capitale = float(self.d_capitale.text())
            interessi = float(self.d_interessi.text() or 0.0)
            num_rate = int(self.d_rate.text())
            totale_debito = capitale + interessi

            rata_txt = self.d_rata_custom.text()
            rata = float(rata_txt) if rata_txt else (totale_debito / num_rate)

            deb = Debito(
                id=None,
                nome=self.d_nome.text(),
                ambito=self.d_ambito.currentText(),
                capitale=capitale,
                interessi=interessi,
                num_rate=num_rate,
                rata=rata,
                data_inizio=self.d_data.text(),
            )
            self.repo.add_debito_and_generate_scadenze(deb)
            self.d_nome.clear()
            self.d_capitale.clear()
            self.d_interessi.clear()
            self.d_rate.clear()
            self.d_rata_custom.clear()
            self.trigger_async_refresh()
            QMessageBox.information(self, "Successo", "Debito registrato e scadenze generate correttamente.")
        except Exception as ex:
            logger.exception("Errore nella registrazione del debito.")
            QMessageBox.warning(self, "Errore", f"Impossibile registrare il debito: {ex}")

    def action_elimina_debito(self) -> None:
        idx = self.view_debiti.currentIndex()
        if idx.isValid():
            item: Optional[Debito] = self.model_debiti.get_row(idx.row())
            if item and item.id is not None:
                self.repo.delete_debito(item.id)
                self.trigger_async_refresh()

    def closeEvent(self, event: Any) -> None:
        """Intercetta la chiusura per arrestare in sicurezza i thread Qt secondari."""
        self.worker_thread.quit()
        self.worker_thread.wait()
        super().closeEvent(event)


# ==============================================================================
# APPLICATION ENTRY POINT
# ==============================================================================


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyleSheet(MODERN_STYLE)

    db_manager = DatabaseManager(DB_FILE)
    repository = FinanceRepository(db_manager)

    window = FinanzeApp(repository)
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()