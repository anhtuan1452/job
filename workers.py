from __future__ import annotations

import logging
from pathlib import Path
import tempfile

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from ai_subtitle_translator.config import AppConfig
from ai_subtitle_translator.models import SubtitleSegment
from ffmpeg.runner import FFmpegService
from subtitle.extractor import ExtractionContext, SubtitleExtractionService
from subtitle.srt import SRTFormatter
from translator.deepseek_client import DeepSeekTranslator
from translator.tts_client import TextToSpeechClient

logger = logging.getLogger(__name__)


class ExtractionWorker(QObject):
    progressChanged = pyqtSignal(int, str)
    finished = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, config: AppConfig, video_path: str, roi, mode: str) -> None:
        super().__init__()
        self.config = config
        self.video_path = video_path
        self.roi = roi
        self.mode = mode
        self.service = SubtitleExtractionService()

    def run(self) -> None:
        try:
            context = ExtractionContext(
                video_path=self.video_path,
                roi=self.roi,
                frame_step=self.config.video_frame_step,
                similarity_threshold=self.config.subtitle_similarity_threshold,
                confidence_threshold=self.config.ocr_confidence_threshold,
                subtitle_gap_seconds=self.config.subtitle_gap_seconds,
                start_seconds=self.config.extraction_start_seconds,
                end_seconds=self.config.extraction_end_seconds,
                language=self.config.ocr_language,
                whisper_model=self.config.whisper_model,
                whisper_device=self.config.whisper_device,
                mode=self.mode,
            )
            segments = self.service.extract(context, self._on_progress)
            self.finished.emit(segments)
        except Exception as exc:
            logger.exception('Extraction failed')
            self.failed.emit(str(exc))

    def _on_progress(self, value: int, message: str) -> None:
        self.progressChanged.emit(value, message)


class TranslationWorker(QObject):
    progressChanged = pyqtSignal(int, str)
    finished = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, config: AppConfig, segments: list[SubtitleSegment]) -> None:
        super().__init__()
        self.config = config
        self.segments = segments

    def run(self) -> None:
        try:
            translator = DeepSeekTranslator(
                api_key=self.config.deepseek_api_key,
                base_url=self.config.deepseek_base_url,
                model=self.config.deepseek_model,
                temperature=self.config.deepseek_temperature,
                batch_size=self.config.deepseek_batch_size,
            )
            translated = translator.translate_segments(self.segments, self._on_progress)
            self.finished.emit(translated)
        except Exception as exc:
            logger.exception('Translation failed')
            self.failed.emit(str(exc))

    def _on_progress(self, value: int, message: str) -> None:
        self.progressChanged.emit(value, message)


class BatchWorker(QObject):
    progressChanged = pyqtSignal(int, str)
    itemFinished = pyqtSignal(str, str)
    finished = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, config: AppConfig, video_paths: list[str], output_directory: str, mode: str, roi=None) -> None:
        super().__init__()
        self.config = config
        self.video_paths = video_paths
        self.output_directory = Path(output_directory)
        self.mode = mode
        self.roi = roi
        self.service = SubtitleExtractionService()

    def run(self) -> None:
        try:
            self.output_directory.mkdir(parents=True, exist_ok=True)
            translator = DeepSeekTranslator(
                api_key=self.config.deepseek_api_key,
                base_url=self.config.deepseek_base_url,
                model=self.config.deepseek_model,
                temperature=self.config.deepseek_temperature,
                batch_size=self.config.deepseek_batch_size,
            ) if self.config.deepseek_api_key else None

            total = len(self.video_paths)
            for index, video_path in enumerate(self.video_paths, start=1):
                context = ExtractionContext(
                    video_path=video_path,
                    roi=self.roi,
                    frame_step=self.config.video_frame_step,
                    similarity_threshold=self.config.subtitle_similarity_threshold,
                    confidence_threshold=self.config.ocr_confidence_threshold,
                    subtitle_gap_seconds=self.config.subtitle_gap_seconds,
                    start_seconds=self.config.extraction_start_seconds,
                    end_seconds=self.config.extraction_end_seconds,
                    language=self.config.ocr_language,
                    whisper_model=self.config.whisper_model,
                    whisper_device=self.config.whisper_device,
                    mode=self.mode,
                )
                segments = self.service.extract(context, self._on_progress)
                if translator:
                    segments = translator.translate_segments(segments)
                output_name = Path(video_path).stem + ('_translated_vi.srt' if translator else '.srt')
                output_path = self.output_directory / output_name
                SRTFormatter.save(segments, output_path, bilingual=self.config.bilingual_export)
                self.itemFinished.emit(video_path, str(output_path))
                self.progressChanged.emit(int(index / total * 100), f'Processed {Path(video_path).name}')
            self.finished.emit()
        except Exception as exc:
            logger.exception('Batch processing failed')
            self.failed.emit(str(exc))

    def _on_progress(self, value: int, message: str) -> None:
        self.progressChanged.emit(value, message)


class VoiceoverWorker(QObject):
    progressChanged = pyqtSignal(int, str)
    finished = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, config: AppConfig, video_path: str, segments: list[SubtitleSegment], output_path: str) -> None:
        super().__init__()
        self.config = config
        self.video_path = video_path
        self.segments = segments
        self.output_path = output_path

    def run(self) -> None:
        try:
            client = TextToSpeechClient(
                api_key=self.config.tts_api_key,
                base_url=self.config.tts_base_url,
                model=self.config.tts_model,
                voice=self.config.tts_voice,
            )
            with tempfile.TemporaryDirectory(prefix='ai_subtitle_tts_') as temp_dir:
                generated = client.synthesize_segments(self.segments, temp_dir, self._on_progress)
                if not generated:
                    raise RuntimeError('No translated text is available for TTS.')
                voice_files = [(segment.start, path) for segment, path in generated]
                self.progressChanged.emit(85, 'Mixing voiceover into video')
                FFmpegService(self.config.ffmpeg_path).mix_voiceover(
                    self.video_path,
                    voice_files,
                    self.output_path,
                    keep_original_audio=False,
                )
            self.progressChanged.emit(100, 'Voiceover video ready')
            self.finished.emit(self.output_path)
        except Exception as exc:
            logger.exception('Voiceover generation failed')
            self.failed.emit(str(exc))

    def _on_progress(self, value: int, message: str) -> None:
        self.progressChanged.emit(value, message)
