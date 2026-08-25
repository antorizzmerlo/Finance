"""Grafico leggero della liquidita prevista, senza dipendenze esterne."""

from datetime import date
from decimal import Decimal

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class LiquidityChart(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._points: list[tuple[date, Decimal]] = []
        self.setMinimumHeight(190)

    def set_points(self, points: list[tuple[date, Decimal]]) -> None:
        self._points = points
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#1F2937"))
        area = QRectF(58, 18, max(10, self.width() - 78), max(10, self.height() - 52))
        painter.setPen(QPen(QColor("#334155"), 1))
        painter.drawRect(area)
        if len(self._points) < 2:
            painter.setPen(QColor("#CBD5E1"))
            painter.drawText(area, Qt.AlignCenter, "Nessun dato previsionale")
            return

        values = [float(value) for _, value in self._points]
        minimum = min(values)
        maximum = max(values)
        span = max(1.0, maximum - minimum)
        path = QPainterPath()
        for index, (_, value) in enumerate(self._points):
            x = area.left() + area.width() * index / (len(self._points) - 1)
            y = area.bottom() - area.height() * (float(value) - minimum) / span
            point = QPointF(x, y)
            path.moveTo(point) if index == 0 else path.lineTo(point)
        painter.setPen(QPen(QColor("#38BDF8"), 2.4))
        painter.drawPath(path)

        if minimum < 0 < maximum:
            zero_y = area.bottom() - area.height() * (0 - minimum) / span
            painter.setPen(QPen(QColor("#EF4444"), 1, Qt.DashLine))
            painter.drawLine(QPointF(area.left(), zero_y), QPointF(area.right(), zero_y))

        painter.setFont(QFont(painter.font().family(), 8))
        painter.setPen(QColor("#CBD5E1"))
        painter.drawText(QRectF(2, area.top() - 8, 52, 20), Qt.AlignRight, f"{maximum:,.0f}")
        painter.drawText(QRectF(2, area.bottom() - 10, 52, 20), Qt.AlignRight, f"{minimum:,.0f}")
        painter.drawText(QRectF(area.left(), area.bottom() + 6, 90, 18), Qt.AlignLeft, self._points[0][0].strftime("%d/%m/%Y"))
        painter.drawText(QRectF(area.right() - 90, area.bottom() + 6, 90, 18), Qt.AlignRight, self._points[-1][0].strftime("%d/%m/%Y"))
