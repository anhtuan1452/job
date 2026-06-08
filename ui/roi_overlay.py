from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QDialog, QLabel, QVBoxLayout, QWidget


class SelectionOverlay(QWidget):
    roiSelected = pyqtSignal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._start: QPointF | None = None
        self._end: QPointF | None = None
        self._active = False
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setStyleSheet('background-color: transparent;')

    def start_selection(self) -> None:
        self._start = None
        self._end = None
        self._active = True
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocus()
        self.raise_()
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._active and event.button() == Qt.MouseButton.LeftButton:
            self._start = event.position()
            self._end = event.position()
            self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._active and self._start is not None:
            self._end = event.position()
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._active and self._start is not None and event.button() == Qt.MouseButton.LeftButton:
            self._end = event.position()
            self._active = False
            self.unsetCursor()
            roi = self._normalized_roi()
            if roi is not None:
                self.roiSelected.emit(roi)
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(1.0)
        
        if self._active:
            painter.fillRect(self.rect(), QColor(0, 0, 0, 120))
            painter.setPen(QPen(QColor(100, 200, 255, 255), 2, Qt.PenStyle.SolidLine))
            painter.drawText(self.rect().adjusted(20, 20, -20, -20), 0, 'Drag to select subtitle region')
        
        if self._start is not None and self._end is not None:
            rect = QRectF(self._start, self._end).normalized()
            painter.setPen(QPen(Qt.GlobalColor.yellow, 3, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)
            painter.setPen(QPen(Qt.GlobalColor.yellow, 1, Qt.PenStyle.SolidLine))
            painter.drawText(int(rect.x() + 5), int(rect.y() - 5), f'{rect.width():.0f}x{rect.height():.0f}')

    def _normalized_roi(self):
        if self._start is None or self._end is None:
            return None
        rect = QRectF(self._start, self._end).normalized()
        if rect.width() < 8 or rect.height() < 8:
            return None
        width = max(self.width(), 1)
        height = max(self.height(), 1)
        return (
            rect.x() / width,
            rect.y() / height,
            rect.width() / width,
            rect.height() / height,
        )
