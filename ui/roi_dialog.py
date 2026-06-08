from __future__ import annotations

import cv2
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class ROIDialog(QDialog):
    def __init__(self, frame: cv2.typing.MatLike, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Select Subtitle Region')
        self.roi = None
        self._start = None
        self._end = None
        self._active = False

        height, width, channel = frame.shape
        bytes_per_line = channel * width
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        qimg = QImage(rgb.data, width, height, bytes_per_line, QImage.Format.Format_RGB888)
        self.pixmap = QPixmap.fromImage(qimg).scaled(
            960,
            540,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        self.image_label = QLabel()
        self.image_label.setPixmap(self.pixmap)
        self.image_label.setCursor(Qt.CursorShape.CrossCursor)
        self.image_label.mousePressEvent = self._mouse_press
        self.image_label.mouseMoveEvent = self._mouse_move
        self.image_label.mouseReleaseEvent = self._mouse_release
        self.image_label.paintEvent = self._paint_label

        self.btn_ok = QPushButton('OK')
        self.btn_cancel = QPushButton('Cancel')
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)

        buttons = QHBoxLayout()
        buttons.addWidget(QLabel('Drag on the frame to select the subtitle region.'), 1)
        buttons.addWidget(self.btn_cancel)
        buttons.addWidget(self.btn_ok)

        layout = QVBoxLayout(self)
        layout.addWidget(self.image_label)
        layout.addLayout(buttons)
        self.setFixedSize(self.sizeHint())

    def _mouse_press(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = event.position()
            self._end = event.position()
            self._active = True
            self.image_label.update()

    def _mouse_move(self, event):
        if self._active:
            self._end = event.position()
            self.image_label.update()

    def _mouse_release(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._active:
            self._end = event.position()
            self._active = False
            rect = QRectF(self._start, self._end).normalized()
            if rect.width() > 5 and rect.height() > 5:
                width = max(self.pixmap.width(), 1)
                height = max(self.pixmap.height(), 1)
                self.roi = (rect.x() / width, rect.y() / height, rect.width() / width, rect.height() / height)
            self.image_label.update()

    def _paint_label(self, event):
        QLabel.paintEvent(self.image_label, event)
        if self._start is not None and self._end is not None:
            painter = QPainter(self.image_label)
            painter.setPen(QPen(Qt.GlobalColor.yellow, 2, Qt.PenStyle.DashLine))
            painter.drawRect(QRectF(self._start, self._end).normalized())
