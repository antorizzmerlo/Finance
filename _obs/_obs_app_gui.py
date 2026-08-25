import sys
import sqlite3
from datetime import datetime, timedelta
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QTabWidget, QVBoxLayout, 
    QHBoxLayout, QLabel, QLineEdit, QComboBox, QPushButton, 
    QTableWidget, QTableWidgetItem, QMessageBox, QFormLayout, QGridLayout, QFrame
)
from PyQt5.QtCore import Qt

DB_FILE = "finanze.db"

MODERN_STYLE = """
QMainWindow {
    background-color: #1e1e2e;
}
QTabWidget::pane {
    border: 1px solid #313244;
    background: #1e1e2e;
    border-radius: 4px;
}
QTabBar::tab {
    background: #181825;
    color: #cdd6f4;
    padding: 10px 12px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background: #89b4fa;
    color: #11111b;
    font-weight: bold;
}
QWidget {
    background-color: #1e1e2e;
    color: #cdd6f4;
    font-family: 'Segoe UI', Arial, sans-serif;
    font-size: 10pt;
}
QPushButton {
    background-color: #89b4fa;
    color: #11111b;
    border: none;
    padding: 8px 16px;
    border-radius: 6px;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #b4befe;
}
QPushButton#btn_danger {
    background-color: #f38ba8;
    color: #11111b;
}
QPushButton#btn_danger:hover {
    background-color: #eba0ac;
}
QLineEdit, QComboBox {
    background-color: #313244;
    border: 1px solid #45475a;
    padding: 6px;
    border-radius: 4px;
    color: #cdd6f4;
}
QTableWidget {
    background-color: #181825;
    gridline-color: #313244;
    border: 1px solid #313244;
    border-radius: 4px;
}
QHeaderView::section {
    background-color: #313244;
    color: #cdd6f4;
    padding: 6px;
    border: none;
    font-weight: bold;
}
"""

def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS conti (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT, tipo TEXT, saldo_iniziale REAL)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS transazioni_personali (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT, categoria TEXT, tipo TEXT, importo REAL, descrizione TEXT)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS transazioni_agricole (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT, tipo_movimento TEXT, categoria TEXT, descrizione TEXT, imponibile REAL, iva REAL, totale REAL)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS scadenze (id INTEGER PRIMARY KEY AUTOINCREMENT, data_scadenza TEXT, ambito TEXT, descrizione TEXT, importo REAL, stato TEXT DEFAULT 'DA PAGARE')''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS fidi (id INTEGER PRIMARY KEY AUTOINCREMENT, nome_banca TEXT, limite REAL, utilizzato REAL)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS debiti (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT, ambito TEXT, capitale REAL, interessi REAL, num_rate INTEGER, rata REAL, data_inizio TEXT)''')
    
    # Migrazione sicura per colonne aggiunte in seguito
    try:
        cursor.execute("ALTER TABLE fidi ADD COLUMN tasso REAL")
    except sqlite3.OperationalError:
        pass
        
    conn.commit()
    conn.close()

class MetricCard(QFrame):
    def __init__(self, title, value_str, color="#89b4fa"):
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

    def set_value(self, val):
        self.lbl_value.setText(val)

class FinanzeApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Gestionale Finanziario Pro - Personale, P.IVA, Fidi & Debiti con Interessi")
        self.resize(1200, 800)
        
        init_db()
        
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
        
        self.init_dashboard_tab()
        self.init_personale_tab()
        self.init_agricolo_tab()
        self.init_scadenze_tab()
        self.init_fidi_tab()
        self.init_debiti_tab()
        
        self.aggiorna_dati()

    def init_dashboard_tab(self):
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
        btn_aggiorna.clicked.connect(self.aggiorna_dati)
        layout.addWidget(btn_aggiorna)
        
        self.tab_dashboard.setLayout(layout)

    def init_personale_tab(self):
        layout = QVBoxLayout()
        form = QFormLayout()
        self.p_data = QLineEdit(datetime.now().strftime("%Y-%m-%d"))
        self.p_cat = QComboBox()
        self.p_cat.addItems(["Casa", "Alimentari/Spesa", "Trasporti/Auto", "Salute", "Svago", "Risparmio", "Debiti", "Mutui", "Multe", "Finanziamenti", "Fidi", "Interessi Mutui", "Altro"])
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
        btn_salva.clicked.connect(self.salva_personale)
        btn_elimina = QPushButton("Elimina Selezionato")
        btn_elimina.setObjectName("btn_danger")
        btn_elimina.clicked.connect(self.elimina_personale)
        
        self.table_personale = QTableWidget()
        self.table_personale.setColumnCount(6)
        self.table_personale.setHorizontalHeaderLabels(["ID", "Data", "Categoria", "Tipo", "Importo", "Descrizione"])
        self.table_personale.setColumnHidden(0, True)
        
        layout.addLayout(form)
        layout.addWidget(btn_salva)
        layout.addWidget(QLabel("Storico Movimenti Personali:"))
        layout.addWidget(self.table_personale)
        layout.addWidget(btn_elimina)
        self.tab_personale.setLayout(layout)

    def init_agricolo_tab(self):
        layout = QVBoxLayout()
        form = QFormLayout()
        self.a_data = QLineEdit(datetime.now().strftime("%Y-%m-%d"))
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
        btn_salva.clicked.connect(self.salva_agricolo)
        btn_elimina = QPushButton("Elimina Selezionato")
        btn_elimina.setObjectName("btn_danger")
        btn_elimina.clicked.connect(self.elimina_agricolo)
        
        self.table_agricolo = QTableWidget()
        self.table_agricolo.setColumnCount(7)
        self.table_agricolo.setHorizontalHeaderLabels(["ID", "Data", "Tipo", "Categoria", "Imponibile", "IVA", "Totale"])
        self.table_agricolo.setColumnHidden(0, True)
        
        layout.addLayout(form)
        layout.addWidget(btn_salva)
        layout.addWidget(QLabel("Registro P.IVA Agricola:"))
        layout.addWidget(self.table_agricolo)
        layout.addWidget(btn_elimina)
        self.tab_agricolo.setLayout(layout)

    def init_scadenze_tab(self):
        layout = QVBoxLayout()
        form = QFormLayout()
        self.s_data = QLineEdit((datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d"))
        self.s_ambito = QComboBox()
        self.s_ambito.addItems(["personale", "agricolo"])
        self.s_desc = QLineEdit()
        self.s_importo = QLineEdit()
        
        form.addRow("Data Scadenza (AAAA-MM-GG):", self.s_data)
        form.addRow("Ambito:", self.s_ambito)
        form.addRow("Descrizione:", self.s_desc)
        form.addRow("Importo (€):", self.s_importo)
        
        btn_salva = QPushButton("Aggiungi Scadenza")
        btn_salva.clicked.connect(self.salva_scadenza)
        btn_paga = QPushButton("Segna come PAGATA")
        btn_paga.clicked.connect(self.segna_pagata)
        btn_elimina = QPushButton("Elimina Scadenza")
        btn_elimina.setObjectName("btn_danger")
        btn_elimina.clicked.connect(self.elimina_scadenza)
        
        self.table_scadenze = QTableWidget()
        self.table_scadenze.setColumnCount(6)
        self.table_scadenze.setHorizontalHeaderLabels(["ID", "Data", "Ambito", "Descrizione", "Importo", "Stato"])
        self.table_scadenze.setColumnHidden(0, True)
        
        layout.addLayout(form)
        layout.addWidget(btn_salva)
        layout.addWidget(btn_paga)
        layout.addWidget(QLabel("Elenco Scadenze:"))
        layout.addWidget(self.table_scadenze)
        layout.addWidget(btn_elimina)
        self.tab_scadenze.setLayout(layout)

    def init_fidi_tab(self):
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
        btn_salva.clicked.connect(self.salva_fido)
        btn_elimina = QPushButton("Elimina Fido Selezionato")
        btn_elimina.setObjectName("btn_danger")
        btn_elimina.clicked.connect(self.elimina_fido)
        
        self.table_fidi = QTableWidget()
        self.table_fidi.setColumnCount(6)
        self.table_fidi.setHorizontalHeaderLabels(["ID", "Banca", "Limite", "Utilizzato", "Disponibile", "Tasso Passivo (%)"])
        self.table_fidi.setColumnHidden(0, True)
        
        layout.addLayout(form)
        layout.addWidget(btn_salva)
        layout.addWidget(QLabel("Elenco Fidi & Interessi Passivi:"))
        layout.addWidget(self.table_fidi)
        layout.addWidget(btn_elimina)
        self.tab_fidi.setLayout(layout)

    def init_debiti_tab(self):
        layout = QVBoxLayout()
        form = QFormLayout()
        self.d_nome = QLineEdit()
        self.d_ambito = QComboBox()
        self.d_ambito.addItems(["personale", "agricolo"])
        self.d_capitale = QLineEdit()
        self.d_interessi = QLineEdit()
        self.d_rate = QLineEdit()
        self.d_rata_custom = QLineEdit()
        self.d_data = QLineEdit(datetime.now().strftime("%Y-%m-%d"))
        
        form.addRow("Nome Debito / Mutuo:", self.d_nome)
        form.addRow("Ambito:", self.d_ambito)
        form.addRow("Capitale Iniziale (€):", self.d_capitale)
        form.addRow("Interessi Totali (€):", self.d_interessi)
        form.addRow("Numero di Rate:", self.d_rate)
        form.addRow("Rata Mensile (€) [Lascia vuoto per calcolo auto]:", self.d_rata_custom)
        form.addRow("Data Prima Rata (AAAA-MM-GG):", self.d_data)
        
        btn_salva = QPushButton("Registra Debito e Genera Scadenze")
        btn_salva.clicked.connect(self.salva_debit)
        btn_elimina = QPushButton("Elimina Debito Selezionato")
        btn_elimina.setObjectName("btn_danger")
        btn_elimina.clicked.connect(self.elimina_debit)
        
        self.table_debiti = QTableWidget()
        self.table_debiti.setColumnCount(9)
        self.table_debiti.setHorizontalHeaderLabels(["ID", "Nome", "Ambito", "Capitale", "Interessi", "Rate", "Rata", "Totale", "Inizio"])
        self.table_debiti.setColumnHidden(0, True)
        
        layout.addLayout(form)
        layout.addWidget(btn_salva)
        layout.addWidget(QLabel("Elenco Debiti, Mutui & Interessi Attivi:"))
        layout.addWidget(self.table_debiti)
        layout.addWidget(btn_elimina)
        self.tab_debiti.setLayout(layout)

    def salva_personale(self):
        try:
            importo = float(self.p_importo.text())
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("INSERT INTO transazioni_personali (data, categoria, tipo, importo, descrizione) VALUES (?, ?, ?, ?, ?)",
                           (self.p_data.text(), self.p_cat.currentText(), self.p_tipo.currentText(), importo, self.p_desc.text()))
            conn.commit()
            conn.close()
            self.p_importo.clear()
            self.p_desc.clear()
            self.aggiorna_dati()
        except ValueError:
            QMessageBox.warning(self, "Errore", "Importo non valido.")

    def elimina_personale(self):
        row = self.table_personale.currentRow()
        if row >= 0:
            item_id = self.table_personale.item(row, 0).text()
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM transazioni_personali WHERE id = ?", (item_id,))
            conn.commit()
            conn.close()
            self.aggiorna_dati()

    def salva_agricolo(self):
        try:
            imponibile = float(self.a_imponibile.text())
            iva = float(self.a_iva.text())
            totale = imponibile + iva
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("INSERT INTO transazioni_agricole (data, tipo_movimento, categoria, descrizione, imponibile, iva, totale) VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (self.a_data.text(), self.a_tipo.currentText(), self.a_cat.text(), self.a_desc.text(), imponibile, iva, totale))
            conn.commit()
            conn.close()
            self.a_imponibile.clear()
            self.a_iva.clear()
            self.aggiorna_dati()
        except ValueError:
            QMessageBox.warning(self, "Errore", "Valori non validi.")

    def elimina_agricolo(self):
        row = self.table_agricolo.currentRow()
        if row >= 0:
            item_id = self.table_agricolo.item(row, 0).text()
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM transazioni_agricole WHERE id = ?", (item_id,))
            conn.commit()
            conn.close()
            self.aggiorna_dati()

    def salva_scadenza(self):
        try:
            importo = float(self.s_importo.text())
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("INSERT INTO scadenze (data_scadenza, ambito, descrizione, importo) VALUES (?, ?, ?, ?)",
                           (self.s_data.text(), self.s_ambito.currentText(), self.s_desc.text(), importo))
            conn.commit()
            conn.close()
            self.aggiorna_dati()
        except ValueError:
            QMessageBox.warning(self, "Errore", "Importo non valido.")

    def segna_pagata(self):
        row = self.table_scadenze.currentRow()
        if row >= 0:
            item_id = self.table_scadenze.item(row, 0).text()
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("UPDATE scadenze SET stato = 'PAGATO' WHERE id = ?", (item_id,))
            conn.commit()
            conn.close()
            self.aggiorna_dati()

    def elimina_scadenza(self):
        row = self.table_scadenze.currentRow()
        if row >= 0:
            item_id = self.table_scadenze.item(row, 0).text()
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM scadenze WHERE id = ?", (item_id,))
            conn.commit()
            conn.close()
            self.aggiorna_dati()

    def salva_fido(self):
        try:
            nome = self.f_nome.text()
            limite = float(self.f_limite.text())
            utilizzato = float(self.f_utilizzato.text())
            tasso = float(self.f_tasso.text() or 0.0)
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("INSERT INTO fidi (nome_banca, limite, utilizzato, tasso) VALUES (?, ?, ?, ?)", (nome, limite, utilizzato, tasso))
            conn.commit()
            conn.close()
            self.f_nome.clear()
            self.f_limite.clear()
            self.f_utilizzato.clear()
            self.f_tasso.clear()
            self.aggiorna_dati()
        except ValueError:
            QMessageBox.warning(self, "Errore", "Valori non validi.")

    def elimina_fido(self):
        row = self.table_fidi.currentRow()
        if row >= 0:
            item_id = self.table_fidi.item(row, 0).text()
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM fidi WHERE id = ?", (item_id,))
            conn.commit()
            conn.close()
            self.aggiorna_dati()

    def salva_debit(self):
        try:
            nome = self.d_nome.text()
            ambito = self.d_ambito.currentText()
            capitale = float(self.d_capitale.text())
            interessi = float(self.d_interessi.text() or 0.0)
            num_rate = int(self.d_rate.text())
            totale_debito = capitale + interessi
            
            rata_txt = self.d_rata_custom.text()
            if not rata_txt:
                rata = totale_debito / num_rate
            else:
                rata = float(rata_txt)
                
            data_inizio_str = self.d_data.text()
            
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("INSERT INTO debiti (nome, ambito, capitale, interessi, num_rate, rata, data_inizio) VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (nome, ambito, capitale, interessi, num_rate, rata, data_inizio_str))
            
            d_corrente = datetime.strptime(data_inizio_str, "%Y-%m-%d")
            for i in range(num_rate):
                desc_rata = f"Rata {i+1}/{num_rate} - {nome}"
                cursor.execute("INSERT INTO scadenze (data_scadenza, ambito, descrizione, importo) VALUES (?, ?, ?, ?)",
                               (d_corrente.strftime("%Y-%m-%d"), ambito, desc_rata, rata))
                anno = d_corrente.year + (d_corrente.month // 12)
                mese = (d_corrente.month % 12) + 1
                giorno = min(d_corrente.day, [31, 29 if anno % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mese-1])
                d_corrente = d_corrente.replace(year=anno, month=mese, day=giorno)
                
            conn.commit()
            conn.close()
            self.d_nome.clear()
            self.d_capitale.clear()
            self.d_interessi.clear()
            self.d_rate.clear()
            self.d_rata_custom.clear()
            self.aggiorna_dati()
            QMessageBox.information(self, "Successo", "Debito registrato e scadenze generate automaticamente.")
        except ValueError:
            QMessageBox.warning(self, "Errore", "Controlla i campi numerici o il formato data (AAAA-MM-GG).")

    def elimina_debit(self):
        row = self.table_debiti.currentRow()
        if row >= 0:
            item_id = self.table_debiti.item(row, 0).text()
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM debiti WHERE id = ?", (item_id,))
            conn.commit()
            conn.close()
            self.aggiorna_dati()

    def aggiorna_dati(self):
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        cursor.execute("SELECT tipo, SUM(importo) FROM transazioni_personali GROUP BY tipo")
        p_movs = {row[0]: row[1] for row in cursor.fetchall()}
        entrate_pers = p_movs.get('entrata', 0.0)
        uscite_pers = p_movs.get('uscita', 0.0)
        flusso_pers = entrate_pers - uscite_pers
        
        cursor.execute("SELECT tipo_movimento, SUM(totale), SUM(iva) FROM transazioni_agricole GROUP BY tipo_movimento")
        agri_data = {row[0]: {'totale': row[1], 'iva': row[2]} for row in cursor.fetchall()}
        ricavi_agri = agri_data.get('ricavo', {'totale': 0.0, 'iva': 0.0})
        costi_agri = agri_data.get('costo', {'totale': 0.0, 'iva': 0.0})
        utile_agri = ricavi_agri['totale'] - costi_agri['totale']
        diff_iva = ricavi_agri['iva'] - costi_agri['iva']

        cursor.execute("SELECT SUM(limite), SUM(utilizzato), SUM(utilizzato * tasso / 100.0) FROM fidi")
        fido_res = cursor.fetchone()
        tot_disponibile = (fido_res[0] - fido_res[1]) if fido_res and fido_res[0] is not None else 0.0
        tot_interessi_fidi = fido_res[2] if fido_res and fido_res[2] is not None else 0.0

        cursor.execute("SELECT SUM(capitale + interessi) FROM debiti")
        deb_res = cursor.fetchone()
        tot_debiti = deb_res[0] if deb_res and deb_res[0] is not None else 0.0

        oggi = datetime.now().date()
        limite_1w = oggi + timedelta(days=7)
        limite_1m = oggi + timedelta(days=30)
        limite_1y = oggi + timedelta(days=365)

        cursor.execute("SELECT data_scadenza, importo FROM scadenze WHERE stato = 'DA PAGARE'")
        scadenze_aperte = cursor.fetchall()

        spesa_1w = spesa_1m = spesa_1y = 0.0
        for d_str, imp in scadenze_aperte:
            try:
                d_scad = datetime.strptime(d_str, "%Y-%m-%d").date()
                if oggi <= d_scad <= limite_1y:
                    spesa_1y += imp
                    if oggi <= d_scad <= limite_1m:
                        spesa_1m += imp
                        if oggi <= d_scad <= limite_1w:
                            spesa_1w += imp
            except ValueError:
                pass
        
        self.card_p_entrate.set_value(f"€ {entrate_pers:,.2f}")
        self.card_p_uscite.set_value(f"€ {uscite_pers:,.2f}")
        self.card_p_netto.set_value(f"€ {flusso_pers:,.2f}")
        self.card_a_ricavi.set_value(f"€ {ricavi_agri['totale']:,.2f}")
        self.card_a_costi.set_value(f"€ {costi_agri['totale']:,.2f}")
        self.card_a_utile.set_value(f"€ {utile_agri:,.2f}")
        self.card_a_iva.set_value(f"€ {diff_iva:,.2f} " + ("(A Debito)" if diff_iva > 0 else "(A Credito)"))
        self.card_fido_disp.set_value(f"€ {tot_disponibile:,.2f}")
        self.card_interessi_fido.set_value(f"€ {tot_interessi_fidi:,.2f}")
        self.card_debiti_tot.set_value(f"€ {tot_debiti:,.2f}")
        self.card_prev_1w.set_value(f"€ {spesa_1w:,.2f}")
        self.card_prev_1m.set_value(f"€ {spesa_1m:,.2f}")
        self.card_prev_1y.set_value(f"€ {spesa_1y:,.2f}")
        
        cursor.execute("SELECT id, data, categoria, tipo, importo, descrizione FROM transazioni_personali ORDER BY data DESC")
        rows_p = cursor.fetchall()
        self.table_personale.setRowCount(len(rows_p))
        for r_idx, row in enumerate(rows_p):
            for c_idx, val in enumerate(row):
                self.table_personale.setItem(r_idx, c_idx, QTableWidgetItem(str(val)))
                
        cursor.execute("SELECT id, data, tipo_movimento, categoria, imponibile, iva, totale FROM transazioni_agricole ORDER BY data DESC")
        rows_a = cursor.fetchall()
        self.table_agricolo.setRowCount(len(rows_a))
        for r_idx, row in enumerate(rows_a):
            for c_idx, val in enumerate(row):
                self.table_agricolo.setItem(r_idx, c_idx, QTableWidgetItem(str(val)))
                
        cursor.execute("SELECT id, data_scadenza, ambito, descrizione, importo, stato FROM scadenze ORDER BY data_scadenza ASC")
        rows_s = cursor.fetchall()
        self.table_scadenze.setRowCount(len(rows_s))
        for r_idx, row in enumerate(rows_s):
            for c_idx, val in enumerate(row):
                self.table_scadenze.setItem(r_idx, c_idx, QTableWidgetItem(str(val)))

        cursor.execute("SELECT id, nome_banca, limite, utilizzato, tasso FROM fidi")
        rows_f = cursor.fetchall()
        self.table_fidi.setRowCount(len(rows_f))
        for r_idx, row in enumerate(rows_f):
            fid_id, nome, lim, util, tasso = row
            disp = lim - util
            tasso = tasso if tasso is not None else 0.0
            self.table_fidi.setItem(r_idx, 0, QTableWidgetItem(str(fid_id)))
            self.table_fidi.setItem(r_idx, 1, QTableWidgetItem(str(nome)))
            self.table_fidi.setItem(r_idx, 2, QTableWidgetItem(f"€ {lim:,.2f}"))
            self.table_fidi.setItem(r_idx, 3, QTableWidgetItem(f"€ {util:,.2f}"))
            self.table_fidi.setItem(r_idx, 4, QTableWidgetItem(f"€ {disp:,.2f}"))
            self.table_fidi.setItem(r_idx, 5, QTableWidgetItem(f"{tasso:.2f}%"))

        cursor.execute("SELECT id, nome, ambito, capitale, interessi, num_rate, rata, data_inizio FROM debiti")
        rows_d = cursor.fetchall()
        self.table_debiti.setRowCount(len(rows_d))
        for r_idx, row in enumerate(rows_d):
            deb_id, nome, ambito, cap, int_tot, rate, rata, data_inz = row
            tot_deb = cap + int_tot
            self.table_debiti.setItem(r_idx, 0, QTableWidgetItem(str(deb_id)))
            self.table_debiti.setItem(r_idx, 1, QTableWidgetItem(str(nome)))
            self.table_debiti.setItem(r_idx, 2, QTableWidgetItem(str(ambito)))
            self.table_debiti.setItem(r_idx, 3, QTableWidgetItem(f"€ {cap:,.2f}"))
            self.table_debiti.setItem(r_idx, 4, QTableWidgetItem(f"€ {int_tot:,.2f}"))
            self.table_debiti.setItem(r_idx, 5, QTableWidgetItem(str(rate)))
            self.table_debiti.setItem(r_idx, 6, QTableWidgetItem(f"€ {rata:,.2f}"))
            self.table_debiti.setItem(r_idx, 7, QTableWidgetItem(f"€ {tot_deb:,.2f}"))
            self.table_debiti.setItem(r_idx, 8, QTableWidgetItem(str(data_inz)))
                
        conn.close()

if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setStyleSheet(MODERN_STYLE)
    window = FinanzeApp()
    window.show()
    sys.exit(app.exec_())