"""Stile globale dell'app.

Palette scura moderna, leggibile e adatta a dashboard dense.
"""

APP_STYLE = """
QMainWindow, QWidget {
    background: #111827;
    color: #E5E7EB;
    font-family: Segoe UI, Arial, sans-serif;
    font-size: 13px;
}

QFrame#Sidebar {
    background: #0B1220;
    border-right: 1px solid #1F2937;
}

QLabel#Title {
    font-size: 24px;
    font-weight: 700;
    color: #F9FAFB;
}

QLabel#Subtitle {
    color: #9CA3AF;
}

QPushButton {
    background: #1F2937;
    border: 1px solid #374151;
    border-radius: 8px;
    padding: 9px 12px;
    color: #F9FAFB;
}

QPushButton:hover {
    background: #273449;
}

QPushButton#PrimaryButton {
    background: #2563EB;
    border: 1px solid #3B82F6;
}

QPushButton#PrimaryButton:hover {
    background: #1D4ED8;
}

QPushButton#NavButton {
    text-align: left;
    border: 0;
    background: transparent;
    padding: 11px 14px;
}

QPushButton#NavButton:hover {
    background: #172033;
}

QFrame#MetricCard {
    background: #182235;
    border: 1px solid #263247;
    border-radius: 10px;
}

QLabel#MetricLabel {
    color: #9CA3AF;
    font-size: 12px;
}

QLabel#MetricValue {
    color: #F9FAFB;
    font-size: 22px;
    font-weight: 700;
}

QTableWidget {
    background: #111827;
    alternate-background-color: #151F31;
    border: 1px solid #263247;
    border-radius: 8px;
    gridline-color: #263247;
    selection-background-color: #2563EB;
}

QHeaderView::section {
    background: #182235;
    color: #D1D5DB;
    border: 0;
    padding: 8px;
    font-weight: 600;
}

QTableCornerButton::section {
    background: #182235;
    border: 0;
}

QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QTextEdit {
    background: #0F172A;
    border: 1px solid #374151;
    border-radius: 7px;
    padding: 7px;
    color: #F9FAFB;
}
"""
