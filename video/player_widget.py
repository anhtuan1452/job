from __future__ import annotations

from pathlib import Path

import cv2
from PyQt6.QtCore import QUrl, Qt, pyqtSignal
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from ui.roi_dialog import ROIDialog
from ui.roi_overlay import SelectionOverlay


class VideoPlayerWidget(QWidget):
    roiSelected = pyqtSignal(object)
    videoLoaded = pyqtSignal(str)
    playbackStateChanged = pyqtSignal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._video_path = ''
        self._roi = None

        self.media_player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.media_player.setAudioOutput(self.audio_output)

        self.video_container = QWidget(self)
        self.video_stack = QStackedLayout(self.video_container)
        self.video_stack.setStackingMode(QStackedLayout.StackingMode.StackAll)

        self.video_widget = QVideoWidget(self)
        self.media_player.setVideoOutput(self.video_widget)
        self.overlay = SelectionOverlay(self.video_container)
        self.overlay.roiSelected.connect(self._handle_roi_selected)
        self.overlay.hide()

        self.video_stack.addWidget(self.video_widget)
        self.video_stack.addWidget(self.overlay)

        self.play_button = QPushButton('Play')
        self.pause_button = QPushButton('Pause')
        self.open_button = QPushButton('Load Video')
        self.select_roi_button = QPushButton('Select Subtitle Area')
        self.seek_slider = QSlider()
        self.seek_slider.setOrientation(Qt.Orientation.Horizontal)
        self.time_label = QLabel('00:00:00 / 00:00:00')
        self.seek_time_edit = QLineEdit('00:00:00')
        self.seek_time_edit.setMaximumWidth(90)
        self.seek_time_edit.setPlaceholderText('HH:MM:SS')
        self.go_time_button = QPushButton('Go')

        self.play_button.clicked.connect(self.media_player.play)
        self.pause_button.clicked.connect(self.media_player.pause)
        self.open_button.clicked.connect(self.open_video_dialog)
        self.select_roi_button.clicked.connect(self.enable_roi_selection)
        self.seek_slider.sliderMoved.connect(self.media_player.setPosition)
        self.go_time_button.clicked.connect(self.seek_to_time_text)
        self.seek_time_edit.returnPressed.connect(self.seek_to_time_text)
        self.media_player.positionChanged.connect(self._position_changed)
        self.media_player.durationChanged.connect(self._duration_changed)
        self.media_player.playbackStateChanged.connect(self._playback_changed)

        controls = QHBoxLayout()
        controls.addWidget(self.open_button)
        controls.addWidget(self.select_roi_button)
        controls.addWidget(self.play_button)
        controls.addWidget(self.pause_button)
        controls.addWidget(self.seek_slider, 1)
        controls.addWidget(self.time_label)
        controls.addWidget(self.seek_time_edit)
        controls.addWidget(self.go_time_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self.video_container, 1)
        layout.addLayout(controls)
        self.setAcceptDrops(True)

    @property
    def video_path(self) -> str:
        return self._video_path

    @property
    def roi(self):
        return self._roi

    @property
    def current_seconds(self) -> float:
        return max(0.0, self.media_player.position() / 1000.0)

    def load_video(self, path: str) -> None:
        file_path = Path(path)
        if not file_path.exists():
            raise FileNotFoundError(str(file_path))
        self._video_path = str(file_path)
        self.media_player.setSource(QUrl.fromLocalFile(str(file_path)))
        self.media_player.pause()
        self.videoLoaded.emit(self._video_path)

    def open_video_dialog(self) -> None:
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            'Open Video',
            '',
            'Video Files (*.mp4 *.mkv *.avi *.mov);;All Files (*.*)',
        )
        if file_name:
            self.load_video(file_name)

    def enable_roi_selection(self) -> None:
        if not self._video_path:
            QMessageBox.warning(self, 'AI Subtitle Translator', 'Load a video first.')
            return
        self.media_player.pause()
        frame = self._read_current_frame()
        if frame is None:
            QMessageBox.warning(self, 'AI Subtitle Translator', 'Unable to read the current video frame.')
            return
        dialog = ROIDialog(frame, self)
        if dialog.exec() and dialog.roi is not None:
            self._handle_roi_selected(dialog.roi)

    def _handle_roi_selected(self, roi) -> None:
        self._roi = roi
        self.video_widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.roiSelected.emit(roi)
        self.overlay.hide()

    def seek_to_time_text(self) -> None:
        position = self._parse_time_text(self.seek_time_edit.text())
        duration = self.media_player.duration()
        if duration > 0:
            position = min(position, duration)
        self.media_player.setPosition(position)

    def _position_changed(self, position: int) -> None:
        if not self.seek_slider.isSliderDown():
            self.seek_slider.setValue(position)
        formatted = self._format_millis(position)
        self.time_label.setText(f'{formatted} / {self._format_millis(self.media_player.duration())}')
        if not self.seek_time_edit.hasFocus():
            self.seek_time_edit.setText(formatted)

    def _duration_changed(self, duration: int) -> None:
        self.seek_slider.setRange(0, duration)
        self.time_label.setText(f'{self._format_millis(self.media_player.position())} / {self._format_millis(duration)}')

    def _playback_changed(self, state) -> None:
        self.playbackStateChanged.emit(self.media_player.playbackState().name == 'PlayingState')

    @staticmethod
    def _format_millis(value: int) -> str:
        total_seconds = max(0, int(value / 1000))
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f'{hours:02d}:{minutes:02d}:{seconds:02d}'

    @classmethod
    def format_seconds(cls, value: float) -> str:
        return cls._format_millis(int(max(0.0, value) * 1000))

    @classmethod
    def parse_time_seconds(cls, value: str) -> float:
        return cls._parse_time_text(value) / 1000.0

    @staticmethod
    def _parse_time_text(value: str) -> int:
        parts = [part.strip() for part in value.strip().split(':') if part.strip()]
        try:
            numbers = [int(part) for part in parts]
        except ValueError:
            return 0
        if len(numbers) == 1:
            seconds = numbers[0]
        elif len(numbers) == 2:
            seconds = numbers[0] * 60 + numbers[1]
        elif len(numbers) == 3:
            seconds = numbers[0] * 3600 + numbers[1] * 60 + numbers[2]
        else:
            seconds = 0
        return max(0, seconds * 1000)

    def _read_current_frame(self):
        capture = cv2.VideoCapture(self._video_path)
        if not capture.isOpened():
            return None
        try:
            fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
            frame_index = max(0, int((self.media_player.position() / 1000.0) * fps))
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
            success, frame = capture.read()
            if success:
                return frame
            capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
            success, frame = capture.read()
            return frame if success else None
        finally:
            capture.release()

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        urls = event.mimeData().urls()
        if not urls:
            return
        local_path = urls[0].toLocalFile()
        if local_path:
            self.load_video(local_path)
            event.acceptProposedAction()
