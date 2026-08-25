"""Grafico a barre Qt nativo per confronti finanziari compatti."""

from decimal import Decimal

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


class BarChart(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._items: list[tuple[str, Decimal, str]] = []
        self.setMinimumHeight(180)

    def set_items(self, items: list[tuple[str, Decimal, str]]) -> None:
        self._items = items
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#1F2937"))
        if not self._items:
            painter.setPen(QColor("#CBD5E1"))
            painter.drawText(self.rect(), Qt.AlignCenter, "Nessun dato")
            return
        margin = 18
        label_height = 38
        area = QRectF(margin, margin, max(10, self.width() - 2 * margin), max(10, self.height() - label_height - margin))
        maximum = max(float(abs(value)) for _, value, _ in self._items) or 1.0
        gap = 10
        width = max(8.0, (area.width() - gap * (len(self._items) - 1)) / len(self._items))
        for index, (label, value, color) in enumerate(self._items):
            height = area.height() * float(abs(value)) / maximum
            x = area.left() + index * (width + gap)
            rect = QRectF(x, area.bottom() - height, width, height)
            painter.fillRect(rect, QColor(color))
            painter.setPen(QColor("#F9FAFB"))
            painter.drawText(QRectF(x, area.bottom() + 4, width, 30), Qt.AlignHCenter | Qt.TextWordWrap, label)
            painter.drawText(QRectF(x, max(area.top(), rect.top() - 20), width, 18), Qt.AlignCenter, f"{value:,.0f}")
