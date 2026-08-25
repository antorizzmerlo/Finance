"""Card KPI riusabile per la dashboard."""

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout


class MetricCard(QFrame):
    """Mostra un numero importante con etichetta breve."""

    def __init__(self, label: str, value: str, accent: str = "#60A5FA") -> None:
        super().__init__()
        self.setObjectName("MetricCard")

        self.label = QLabel(label)
        self.label.setObjectName("MetricLabel")

        self.value = QLabel(value)
        self.value.setObjectName("MetricValue")
        self.value.setStyleSheet(f"color: {accent};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)
        layout.addWidget(self.label)
        layout.addWidget(self.value)

    def set_value(self, value: str) -> None:
        """Aggiorna il valore mostrato."""

        self.value.setText(value)

