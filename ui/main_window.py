from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import QThread, Qt, QUrl
from PyQt6.QtGui import QAction, QDesktopServices, QKeySequence
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QProgressBar,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ai_subtitle_translator.config import AppConfig
from ai_subtitle_translator.models import SubtitleSegment
from ai_subtitle_translator.version import APP_VERSION
from database.cache import SubtitleCache
from ffmpeg.runner import FFmpegService
from subtitle.srt import SRTFormatter
from video.player_widget import VideoPlayerWidget
from workers import BatchWorker, ExtractionWorker, TranslationWorker, VoiceoverWorker

logger = logging.getLogger(__name__)


class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle('API Settings')
        self.config = config

        self.deepseek_key_edit = QLineEdit(config.deepseek_api_key)
        self.deepseek_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.deepseek_base_edit = QLineEdit(config.deepseek_base_url)
        self.deepseek_model_edit = QLineEdit(config.deepseek_model)
        self.deepseek_batch_edit = QLineEdit(str(config.deepseek_batch_size))
        self.update_url_edit = QLineEdit(config.update_download_url)

        deepseek_box = QGroupBox('Translation API')
        deepseek_form = QFormLayout(deepseek_box)
        deepseek_form.addRow('DeepSeek API key', self.deepseek_key_edit)
        deepseek_form.addRow('Base URL', self.deepseek_base_edit)
        deepseek_form.addRow('Model', self.deepseek_model_edit)
        deepseek_form.addRow('Batch size', self.deepseek_batch_edit)
        deepseek_form.addRow('Update URL', self.update_url_edit)

        self.tts_key_edit = QLineEdit(config.tts_api_key)
        self.tts_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.tts_base_edit = QLineEdit(config.tts_base_url)
        self.tts_model_edit = QLineEdit(config.tts_model)
        self.tts_voice_edit = QLineEdit(config.tts_voice)

        tts_box = QGroupBox('AI Voice API')
        tts_form = QFormLayout(tts_box)
        tts_form.addRow('TTS API key', self.tts_key_edit)
        tts_form.addRow('Base URL', self.tts_base_edit)
        tts_form.addRow('Model', self.tts_model_edit)
        tts_form.addRow('Voice', self.tts_voice_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(deepseek_box)
        layout.addWidget(tts_box)
        layout.addWidget(buttons)
        self.resize(520, self.sizeHint().height())

    def apply_to_config(self) -> None:
        self.config.deepseek_api_key = self.deepseek_key_edit.text().strip()
        self.config.deepseek_base_url = self.deepseek_base_edit.text().strip() or 'https://api.deepseek.com'
        self.config.deepseek_model = self.deepseek_model_edit.text().strip() or 'deepseek-chat'
        try:
            self.config.deepseek_batch_size = max(1, int(self.deepseek_batch_edit.text() or '10'))
        except ValueError:
            self.config.deepseek_batch_size = 10
        self.config.tts_api_key = self.tts_key_edit.text().strip()
        self.config.tts_base_url = self.tts_base_edit.text().strip() or 'https://api.openai.com/v1'
        self.config.tts_model = self.tts_model_edit.text().strip() or 'tts-1'
        self.config.tts_voice = self.tts_voice_edit.text().strip() or 'alloy'
        self.config.update_download_url = self.update_url_edit.text().strip()


class MainWindow(QMainWindow):
    def __init__(
        self,
        config: AppConfig,
        license_info=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.license_info = license_info
        self.cache = SubtitleCache() if config.cache_enabled else None
        self.ffmpeg = FFmpegService(config.ffmpeg_path)
        self.segments: list[SubtitleSegment] = []
        self.current_row = -1
        self._threads: list[QThread] = []
        self._current_roi = None

        self._build_ui()
        self._apply_dark_theme()
        self._create_actions()
        self._update_window_title()

    def _update_window_title(self) -> None:
        base = f'AI Subtitle Translator  v{APP_VERSION}'
        if self.license_info is not None:
            customer = self.license_info.customer or ''
            expires = self.license_info.expires_at or ''
            # Rút gọn ngày: chỉ lấy phần date YYYY-MM-DD
            if expires and 'T' in expires:
                expires = expires.split('T')[0]
            if customer:
                base += f'  —  {customer}'
            if expires:
                base += f'  (expires {expires})'
        self.setWindowTitle(base)

    def _build_ui(self) -> None:
        self.video_player = VideoPlayerWidget(self)
        self.video_player.roiSelected.connect(self._on_roi_selected)
        self.video_player.videoLoaded.connect(self._on_video_loaded)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(['OCR Subtitle Extraction', 'Audio Speech Recognition', 'Hybrid Mode'])

        self.ocr_lang_combo = QComboBox()
        self.ocr_lang_combo.addItems(['en', 'ch', 'japan', 'korean', 'latin', 'arabic'])
        self.ocr_lang_combo.setCurrentText(self.config.ocr_language)

        self.frame_step_edit = QLineEdit(str(self.config.video_frame_step))
        self.frame_step_edit.setMaximumWidth(80)
        self.start_time_edit = QLineEdit(VideoPlayerWidget.format_seconds(self.config.extraction_start_seconds))
        self.start_time_edit.setMaximumWidth(85)
        self.end_time_edit = QLineEdit(VideoPlayerWidget.format_seconds(self.config.extraction_end_seconds))
        self.end_time_edit.setMaximumWidth(85)
        self.set_start_button = QPushButton('Set start')
        self.set_end_button = QPushButton('Set end')

        self.whisper_model_combo = QComboBox()
        self.whisper_model_combo.addItems(['tiny', 'base', 'small', 'medium'])
        self.whisper_model_combo.setCurrentText(self.config.whisper_model)

        self.bilingual_check = QCheckBox('Bilingual mode')
        self.bilingual_check.setChecked(self.config.bilingual_export)

        extraction_box = QGroupBox('Extraction Settings')
        extraction_layout = QHBoxLayout(extraction_box)
        extraction_layout.addWidget(QLabel('Mode'))
        extraction_layout.addWidget(self.mode_combo)
        extraction_layout.addWidget(QLabel('OCR lang'))
        extraction_layout.addWidget(self.ocr_lang_combo)
        extraction_layout.addWidget(QLabel('Frame step'))
        extraction_layout.addWidget(self.frame_step_edit)
        extraction_layout.addWidget(QLabel('Start'))
        extraction_layout.addWidget(self.start_time_edit)
        extraction_layout.addWidget(self.set_start_button)
        extraction_layout.addWidget(QLabel('End'))
        extraction_layout.addWidget(self.end_time_edit)
        extraction_layout.addWidget(self.set_end_button)
        extraction_layout.addWidget(QLabel('Whisper'))
        extraction_layout.addWidget(self.whisper_model_combo)
        extraction_layout.addWidget(self.bilingual_check)

        self.subtitle_table = QTableWidget(0, 6)
        self.subtitle_table.setHorizontalHeaderLabels(['#', 'Start', 'End', 'Original', 'Vietnamese', 'Source'])
        self.subtitle_table.itemSelectionChanged.connect(self._load_selected_segment)
        self.subtitle_table.itemChanged.connect(self._on_table_item_changed)

        self.original_editor = QPlainTextEdit()
        self.translated_editor = QPlainTextEdit()
        self.original_editor.setPlaceholderText('Original subtitle')
        self.translated_editor.setPlaceholderText('Vietnamese translation')

        editor_box = QWidget()
        editor_layout = QVBoxLayout(editor_box)
        editor_layout.addWidget(QLabel('Original subtitle'))
        editor_layout.addWidget(self.original_editor)
        editor_layout.addWidget(QLabel('Vietnamese translation'))
        editor_layout.addWidget(self.translated_editor)

        self.progress_bar = QProgressBar()
        self.progress_label = QLabel('Ready')

        self.load_button = QPushButton('Load Video')
        self.roi_button = QPushButton('Select Subtitle Area')
        self.ocr_button = QPushButton('Start OCR')
        self.translate_button = QPushButton('Translate')
        self.export_button = QPushButton('Export SRT')
        self.burn_button = QPushButton('Burn Video')
        self.batch_button = QPushButton('Batch Process')
        self.save_edit_button = QPushButton('Apply Manual Edit')
        self.settings_button = QPushButton('Settings')
        self.voiceover_button = QPushButton('AI Voiceover')

        self.load_button.clicked.connect(self._load_video)
        self.roi_button.clicked.connect(self.video_player.enable_roi_selection)
        self.set_start_button.clicked.connect(self._set_start_time_from_player)
        self.set_end_button.clicked.connect(self._set_end_time_from_player)
        self.ocr_button.clicked.connect(self._start_extraction)
        self.translate_button.clicked.connect(self._start_translation)
        self.export_button.clicked.connect(self._export_srt)
        self.burn_button.clicked.connect(self._burn_video)
        self.batch_button.clicked.connect(self._batch_process)
        self.save_edit_button.clicked.connect(self._apply_manual_edit)
        self.settings_button.clicked.connect(self._open_settings)
        self.voiceover_button.clicked.connect(self._start_voiceover)

        button_row = QHBoxLayout()
        for button in [
            self.load_button,
            self.roi_button,
            self.ocr_button,
            self.translate_button,
            self.export_button,
            self.burn_button,
            self.voiceover_button,
            self.batch_button,
            self.save_edit_button,
            self.settings_button,
        ]:
            button_row.addWidget(button)
        button_row.addStretch(1)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.addWidget(extraction_box)
        right_layout.addWidget(self.subtitle_table, 3)
        right_layout.addWidget(editor_box, 2)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.video_player)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)

        central = QWidget()
        main_layout = QVBoxLayout(central)
        main_layout.addWidget(splitter, 1)
        main_layout.addLayout(button_row)
        self.setCentralWidget(central)

        status = QStatusBar(self)
        status.addPermanentWidget(self.progress_bar, 1)
        status.addPermanentWidget(self.progress_label, 0)
        self.setStatusBar(status)

    def _create_actions(self) -> None:
        open_action = QAction('Open Video', self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self._load_video)
        self.addAction(open_action)

        open_proj_action = QAction('Open Project...', self)
        open_proj_action.setShortcut(QKeySequence('Ctrl+O'))
        open_proj_action.triggered.connect(self._open_project)
        self.addAction(open_proj_action)

        save_proj_action = QAction('Save Project...', self)
        save_proj_action.setShortcut(QKeySequence('Ctrl+S'))
        save_proj_action.triggered.connect(self._save_project)
        self.addAction(save_proj_action)

        export_action = QAction('Export Subtitles...', self)
        export_action.setShortcut(QKeySequence('Ctrl+E'))
        export_action.triggered.connect(self._export_srt)
        self.addAction(export_action)

        file_menu = self.menuBar().addMenu('File')
        file_menu.addAction(open_action)
        file_menu.addSeparator()
        file_menu.addAction(open_proj_action)
        file_menu.addAction(save_proj_action)
        file_menu.addSeparator()
        file_menu.addAction(export_action)

        license_action = QAction('License Info', self)
        license_action.triggered.connect(self._show_license_info)

        update_action = QAction('Check for Updates', self)
        update_action.triggered.connect(self._show_manual_update)

        help_menu = self.menuBar().addMenu('Help')
        help_menu.addAction(license_action)
        help_menu.addSeparator()
        help_menu.addAction(update_action)

    def _apply_dark_theme(self) -> None:
        self.setStyleSheet(
            '''
            QMainWindow, QWidget {
                background: #121212;
                color: #e6e6e6;
                font-size: 13px;
            }
            QGroupBox {
                border: 1px solid #333;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 4px;
            }
            QTableWidget, QPlainTextEdit, QLineEdit, QComboBox {
                background: #1c1c1c;
                border: 1px solid #333;
                border-radius: 6px;
                selection-background-color: #2f6feb;
            }
            QPushButton {
                background: #2b2b2b;
                border: 1px solid #404040;
                border-radius: 6px;
                padding: 8px 12px;
            }
            QPushButton:hover {
                background: #333;
            }
            QPushButton:pressed {
                background: #444;
            }
            QProgressBar {
                border: 1px solid #333;
                border-radius: 6px;
                text-align: center;
                background: #1c1c1c;
            }
            QProgressBar::chunk {
                background-color: #2f6feb;
            }
            '''
        )

    def _load_video(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            'Open Video',
            self.config.last_video_path or '',
            'Video Files (*.mp4 *.mkv *.avi *.mov);;All Files (*.*)',
        )
        if not file_path:
            return
        try:
            self.video_player.load_video(file_path)
        except Exception as exc:
            self._error(f'Cannot load video:\n{exc}')
            return
        self.config.last_video_path = file_path
        self._save_config()

    def _on_video_loaded(self, path: str) -> None:
        self.statusBar().showMessage(f'Loaded video: {path}', 5000)
        self.progress_label.setText('Video loaded')

    def _on_roi_selected(self, roi) -> None:
        self._current_roi = roi
        self.statusBar().showMessage(f'ROI selected: {roi}', 5000)
        self.progress_label.setText('Subtitle region selected')

    def _set_start_time_from_player(self) -> None:
        self.start_time_edit.setText(VideoPlayerWidget.format_seconds(self.video_player.current_seconds))

    def _set_end_time_from_player(self) -> None:
        self.end_time_edit.setText(VideoPlayerWidget.format_seconds(self.video_player.current_seconds))

    def _selected_mode(self) -> str:
        text = self.mode_combo.currentText()
        return {
            'OCR Subtitle Extraction': 'ocr',
            'Audio Speech Recognition': 'speech',
            'Hybrid Mode': 'hybrid',
        }.get(text, 'hybrid')

    def _start_extraction(self) -> None:
        if not self.video_player.video_path:
            self._warn('Load a video first.')
            return
        self._save_config()
        self._run_worker(
            ExtractionWorker,
            self._on_extraction_finished,
            video_path=self.video_player.video_path,
            roi=self._current_roi,
            mode=self._selected_mode(),
        )

    def _on_extraction_finished(self, segments: list[SubtitleSegment]) -> None:
        self.segments = segments
        self._refresh_table()
        self.progress_label.setText(f'Extracted {len(segments)} subtitle segments')
        self.progress_bar.setValue(100)

    def _start_translation(self) -> None:
        if not self.segments:
            self._warn('Run OCR or Whisper extraction first.')
            return
        if not self.config.deepseek_api_key:
            self._warn('DeepSeek API key is missing. Open Settings and save it first.')
            return
        self._run_worker(
            TranslationWorker,
            self._on_translation_finished,
            segments=self.segments,
        )

    def _on_translation_finished(self, segments: list[SubtitleSegment]) -> None:
        self.segments = segments
        self._refresh_table()
        self.progress_label.setText(f'Translated {len(segments)} subtitle segments')
        self.progress_bar.setValue(100)

    def _open_project(self) -> None:
        file_name, _ = QFileDialog.getOpenFileName(
            self, 'Open Project', self.config.last_project_path or '', 'AIST Project Files (*.aist)'
        )
        if not file_name:
            return
        
        try:
            import json
            with open(file_name, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            self.config.last_project_path = file_name
            video_path = data.get('video_path', '')
            if video_path and Path(video_path).exists():
                self.video_player.load_video(video_path)
            
            self.segments = []
            for seg_data in data.get('segments', []):
                seg = SubtitleSegment(**seg_data)
                self.segments.append(seg)
            
            self._refresh_table()
            self.statusBar().showMessage(f'Loaded project: {file_name}', 5000)
            self.progress_label.setText(f'Loaded {len(self.segments)} segments')
            self.progress_bar.setValue(100)
        except Exception as e:
            self._warn(f'Failed to load project:\n{e}')

    def _save_project(self) -> None:
        if not self.segments and not self.video_player.video_path:
            self._warn('Nothing to save.')
            return

        file_name, _ = QFileDialog.getSaveFileName(
            self, 'Save Project', self.config.last_project_path or '', 'AIST Project Files (*.aist)'
        )
        if not file_name:
            return

        try:
            from dataclasses import asdict
            import json
            
            data = {
                'video_path': self.video_player.video_path,
                'segments': [asdict(seg) for seg in self.segments]
            }
            
            with open(file_name, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                
            self.config.last_project_path = file_name
            self.statusBar().showMessage(f'Project saved: {file_name}', 5000)
        except Exception as e:
            self._warn(f'Failed to save project:\n{e}')

    def _export_srt(self) -> None:
        if not self.segments:
            self._warn('Nothing to export yet.')
            return
            
        from PyQt6.QtWidgets import QInputDialog
        export_types = ['Original Only', 'Translated Only', 'Bilingual']
        choice, ok = QInputDialog.getItem(self, 'Export Subtitles', 'Select export format:', export_types, 2, False)
        if not ok or not choice:
            return
            
        file_name, _ = QFileDialog.getSaveFileName(
            self,
            'Save SRT',
            str(Path(self.video_player.video_path).with_suffix('.srt')) if self.video_player.video_path else '',
            'SRT Files (*.srt)',
        )
        if not file_name:
            return
            
        bilingual = choice == 'Bilingual'
        
        # Temporary modify segments if Original Only or Translated Only requested
        original_segments = self.segments
        export_segments = []
        
        for seg in self.segments:
            from dataclasses import replace
            new_seg = replace(seg)
            if choice == 'Original Only':
                new_seg.translated_text = ''
            elif choice == 'Translated Only':
                new_seg.text = new_seg.translated_text or new_seg.text
                new_seg.translated_text = ''
            export_segments.append(new_seg)

        SRTFormatter.save(export_segments, file_name, bilingual=bilingual)
        self.statusBar().showMessage(f'Exported: {file_name}', 5000)
        self.statusBar().showMessage(f'Saved {file_name}', 5000)

    def _burn_video(self) -> None:
        if not self.video_player.video_path:
            self._warn('Load a video first.')
            return
        subtitle_path = self._ensure_current_srt()
        if subtitle_path is None:
            subtitle_path, _ = QFileDialog.getOpenFileName(self, 'Select SRT', '', 'SRT Files (*.srt)')
            if not subtitle_path:
                return
        output_path, _ = QFileDialog.getSaveFileName(
            self,
            'Save Burned Video',
            str(Path(self.video_player.video_path).with_name(Path(self.video_player.video_path).stem + '_burned.mp4')),
            'Video Files (*.mp4)',
        )
        if not output_path:
            return
        try:
            self.ffmpeg.burn_subtitles(self.video_player.video_path, subtitle_path, output_path)
            self.statusBar().showMessage(f'Burned video saved: {output_path}', 7000)
        except Exception as exc:
            self._error(str(exc))

    def _ensure_current_srt(self) -> Path | None:
        if not self.video_player.video_path or not self.segments:
            return None
        output = Path(self.video_player.video_path).with_suffix('.translated_vi.srt')
        SRTFormatter.save(self.segments, output, bilingual=self.bilingual_check.isChecked())
        return output

    def _start_voiceover(self) -> None:
        if not self.video_player.video_path:
            self._warn('Load a video first.')
            return
        if not self.segments:
            self._warn('Run OCR and translation first.')
            return
        if not any(segment.translated_text.strip() for segment in self.segments):
            self._warn('Translate subtitles first so the AI voice can read Vietnamese.')
            return
        if not self.config.tts_api_key:
            self._warn('TTS API key is missing. Open Settings and save it first.')
            return
        output_path, _ = QFileDialog.getSaveFileName(
            self,
            'Save Voiceover Video',
            str(Path(self.video_player.video_path).with_name(Path(self.video_player.video_path).stem + '_voiceover.mp4')),
            'Video Files (*.mp4)',
        )
        if not output_path:
            return
        self._save_config()
        self._run_worker(
            VoiceoverWorker,
            self._on_voiceover_finished,
            video_path=self.video_player.video_path,
            segments=self.segments,
            output_path=output_path,
        )

    def _on_voiceover_finished(self, output_path: str) -> None:
        self.statusBar().showMessage(f'Voiceover video saved: {output_path}', 7000)
        self.progress_label.setText('Voiceover video ready')

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self.config, self)
        if dialog.exec():
            dialog.apply_to_config()
            self._save_config()
            self.statusBar().showMessage('API settings saved', 5000)

    def _show_license_info(self) -> None:
        if self.license_info is None:
            QMessageBox.information(self, 'License Info', 'No license is currently active.')
            return
        info = self.license_info
        expires = info.expires_at or 'no expiry'
        if expires and 'T' in expires:
            expires = expires.split('T')[0]
        msg = (
            f'Customer : {info.customer}\n'
            f'Plan     : {info.plan}\n'
            f'Status   : {info.status}\n'
            f'Expires  : {expires}\n'
            f'Product  : {info.product}'
        )
        QMessageBox.information(self, 'License Info', msg)

    def _show_manual_update(self) -> None:
        download_url = self.config.update_download_url.strip()
        current = f'Current version: {APP_VERSION}'

        if download_url:
            msg_box = QMessageBox(self)
            msg_box.setWindowTitle('Check for Updates')
            msg_box.setIcon(QMessageBox.Icon.Information)
            msg_box.setText(current)
            msg_box.setInformativeText(
                f'A newer installer may be available.\n\nDownload URL:\n{download_url}'
            )
            open_btn = msg_box.addButton('Open Download Page', QMessageBox.ButtonRole.ActionRole)
            msg_box.addButton(QMessageBox.StandardButton.Close)
            msg_box.exec()
            if msg_box.clickedButton() is open_btn:
                QDesktopServices.openUrl(QUrl(download_url))
        else:
            QMessageBox.information(
                self,
                'Check for Updates',
                f'{current}\n\nNo download URL is configured.\n'
                'Go to Settings → Update URL to set one,\n'
                'or contact the seller for the latest installer.',
            )

    def _batch_process(self) -> None:
        video_paths, _ = QFileDialog.getOpenFileNames(
            self,
            'Select Videos for Batch Processing',
            '',
            'Video Files (*.mp4 *.mkv *.avi *.mov)',
        )
        if not video_paths:
            return
        output_directory = QFileDialog.getExistingDirectory(self, 'Choose Output Directory', str(Path(video_paths[0]).parent))
        if not output_directory:
            return
        self._run_worker(
            BatchWorker,
            lambda: self.statusBar().showMessage('Batch processing completed', 5000),
            video_paths=video_paths,
            output_directory=output_directory,
            mode=self._selected_mode(),
            roi=self._current_roi,
        )

    def _apply_manual_edit(self) -> None:
        row = self.subtitle_table.currentRow()
        if row < 0 or row >= len(self.segments):
            return
        self.segments[row].text = self.original_editor.toPlainText().strip() or self.segments[row].text
        self.segments[row].translated_text = self.translated_editor.toPlainText().strip()
        self._refresh_table()

    def _load_selected_segment(self) -> None:
        row = self.subtitle_table.currentRow()
        if row < 0 or row >= len(self.segments):
            return
        if row == self.current_row:
            return
        self.current_row = row
        segment = self.segments[row]
        self.original_editor.blockSignals(True)
        self.translated_editor.blockSignals(True)
        self.original_editor.setPlainText(segment.text)
        self.translated_editor.setPlainText(segment.translated_text)
        self.original_editor.blockSignals(False)
        self.translated_editor.blockSignals(False)

    def _on_table_item_changed(self, item) -> None:
        row = item.row()
        if row < 0 or row >= len(self.segments):
            return
        segment = self.segments[row]
        if item.column() == 3:
            segment.text = item.text().strip()
        elif item.column() == 4:
            segment.translated_text = item.text().strip()

    def _refresh_table(self) -> None:
        self.subtitle_table.blockSignals(True)
        self.subtitle_table.setRowCount(len(self.segments))
        for row, segment in enumerate(self.segments):
            values = [
                str(segment.index),
                SRTFormatter.format_timestamp(segment.start),
                SRTFormatter.format_timestamp(segment.end),
                segment.text,
                segment.translated_text,
                segment.source,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column in {0, 1, 2, 5}:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.subtitle_table.setItem(row, column, item)
        self.subtitle_table.blockSignals(False)

    def _save_config(self) -> None:
        self.config.ocr_language = self.ocr_lang_combo.currentText()
        try:
            self.config.video_frame_step = max(1, int(self.frame_step_edit.text() or '15'))
        except ValueError:
            self.config.video_frame_step = 15
            self.frame_step_edit.setText('15')
        self.config.extraction_start_seconds = VideoPlayerWidget.parse_time_seconds(self.start_time_edit.text())
        self.config.extraction_end_seconds = VideoPlayerWidget.parse_time_seconds(self.end_time_edit.text())
        self.config.update_download_url = self.config.update_download_url.strip()
        self.config.whisper_model = self.whisper_model_combo.currentText()
        self.config.bilingual_export = self.bilingual_check.isChecked()
        self.config.save()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_config()
        super().closeEvent(event)

    def _run_worker(self, worker_cls, finished_handler, **kwargs) -> None:
        thread = QThread(self)
        worker = worker_cls(self.config, **kwargs)
        thread.worker = worker  # type: ignore[attr-defined]
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progressChanged.connect(self._on_progress)
        worker.finished.connect(finished_handler)
        worker.failed.connect(self._error)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(thread.quit)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        self._threads.append(thread)
        thread.start()
        self.progress_bar.setValue(0)
        self.progress_label.setText('Working...')
        thread.finished.connect(lambda: self._cleanup_thread(thread))

    def _cleanup_thread(self, thread: QThread) -> None:
        self._threads = [item for item in self._threads if item is not thread]

    def _on_progress(self, value: int, message: str) -> None:
        self.progress_bar.setValue(value)
        self.progress_label.setText(message)

    def _warn(self, message: str) -> None:
        QMessageBox.warning(self, 'AI Subtitle Translator', message)

    def _error(self, message: str) -> None:
        QMessageBox.critical(self, 'AI Subtitle Translator', message)
