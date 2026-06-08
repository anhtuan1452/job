from __future__ import annotations

import logging
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Callable

import cv2

from ai_subtitle_translator.models import SubtitleSegment
from ocr.paddle_engine import PaddleOCREngine
from ocr.whisper_engine import WhisperSpeechEngine

logger = logging.getLogger(__name__)
ProgressCallback = Callable[[int, str], None]


@dataclass(slots=True)
class ExtractionContext:
    video_path: str
    roi: tuple[float, float, float, float] | None
    frame_step: int
    similarity_threshold: float
    confidence_threshold: float
    subtitle_gap_seconds: float
    start_seconds: float
    end_seconds: float
    language: str
    whisper_model: str
    whisper_device: str
    mode: str


class SubtitleExtractionService:
    def __init__(self) -> None:
        self._ocr_engines: dict[str, PaddleOCREngine] = {}
        self._whisper_engine: WhisperSpeechEngine | None = None

    def _get_ocr_engine(self, language: str) -> PaddleOCREngine:
        if language not in self._ocr_engines:
            self._ocr_engines[language] = PaddleOCREngine(language=language)
        return self._ocr_engines[language]

    def _get_whisper_engine(self, model_name: str, device: str) -> WhisperSpeechEngine:
        if self._whisper_engine is None or self._whisper_engine.model_name != model_name or self._whisper_engine.device != device:
            self._whisper_engine = WhisperSpeechEngine(model_name=model_name, device=device)
        return self._whisper_engine

    @staticmethod
    def _clean_text(text: str) -> str:
        normalized = ' '.join(text.replace('\r', '\n').split())
        return normalized.strip()

    @staticmethod
    def _similarity(left: str, right: str) -> float:
        if not left or not right:
            return 0.0
        return SequenceMatcher(None, left.lower(), right.lower()).ratio()

    def extract(self, context: ExtractionContext, progress: ProgressCallback | None = None) -> list[SubtitleSegment]:
        mode = context.mode.lower()
        if mode == 'ocr':
            return self._extract_ocr(context, progress)
        if mode == 'speech':
            return self._extract_whisper(context, progress)
        return self._extract_hybrid(context, progress)

    def _extract_ocr(self, context: ExtractionContext, progress: ProgressCallback | None = None) -> list[SubtitleSegment]:
        capture = cv2.VideoCapture(context.video_path)
        if not capture.isOpened():
            raise RuntimeError(f'Unable to open video: {context.video_path}')

        fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
        total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        engine = self._get_ocr_engine(context.language)

        segments: list[SubtitleSegment] = []
        active_text = ''
        active_start = 0.0
        last_seen = 0.0
        best_confidence = 0.0
        start_seconds = max(0.0, context.start_seconds)
        end_seconds = max(0.0, context.end_seconds)
        start_frame = int(start_seconds * fps)
        end_frame = int(end_seconds * fps) if end_seconds > start_seconds else (total_frames if total_frames else 2**31 - 1)
        if total_frames:
            start_frame = min(start_frame, max(total_frames - 1, 0))
            end_frame = min(end_frame, total_frames)
        frame_index = start_frame
        processed_frames = 0

        try:
            while frame_index < end_frame:
                capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
                success, frame = capture.read()
                if not success:
                    break
                timestamp = frame_index / fps
                cropped = self._crop_frame(frame, context.roi)
                result = engine.recognize(cropped)
                text = self._clean_text(result.text) if result.confidence >= context.confidence_threshold else ''
                processed_frames += 1
                if progress and total_frames:
                    percent = min(100, int((frame_index - start_frame) / max(end_frame - start_frame, 1) * 100))
                    progress(percent, f'OCR sample {processed_frames} at frame {frame_index}/{total_frames}')

                if text:
                    if not active_text:
                        active_text = text
                        active_start = timestamp
                        last_seen = timestamp
                        best_confidence = result.confidence
                    else:
                        similarity = self._similarity(active_text, text)
                        if similarity >= context.similarity_threshold:
                            if len(text) > len(active_text):
                                active_text = text
                            best_confidence = max(best_confidence, result.confidence)
                            last_seen = timestamp
                        else:
                            segments.append(
                                SubtitleSegment(
                                    index=len(segments) + 1,
                                    start=active_start,
                                    end=max(last_seen + self._frame_duration(fps), timestamp),
                                    text=active_text,
                                    confidence=best_confidence,
                                    source='ocr',
                                )
                            )
                            active_text = text
                            active_start = timestamp
                            last_seen = timestamp
                            best_confidence = result.confidence
                else:
                    if active_text and (timestamp - last_seen) >= context.subtitle_gap_seconds:
                        segments.append(
                            SubtitleSegment(
                                index=len(segments) + 1,
                                start=active_start,
                                end=max(last_seen + self._frame_duration(fps), timestamp),
                                text=active_text,
                                confidence=best_confidence,
                                source='ocr',
                            )
                        )
                        active_text = ''
                        best_confidence = 0.0
                frame_index += max(context.frame_step, 1)

            if active_text:
                duration = end_seconds if end_seconds > start_seconds else capture.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
                if not duration:
                    duration = active_start + self._frame_duration(fps)
                segments.append(
                    SubtitleSegment(
                        index=len(segments) + 1,
                        start=active_start,
                        end=max(last_seen + self._frame_duration(fps), duration),
                        text=active_text,
                        confidence=best_confidence,
                        source='ocr',
                    )
                )
        finally:
            capture.release()

        return self._post_process_segments(segments, context.similarity_threshold)

    def _extract_whisper(self, context: ExtractionContext, progress: ProgressCallback | None = None) -> list[SubtitleSegment]:
        engine = self._get_whisper_engine(context.whisper_model, context.whisper_device)
        result = engine.transcribe(context.video_path)
        segments: list[SubtitleSegment] = []
        for index, item in enumerate(result.segments, start=1):
            text = self._clean_text(str(item.get('text', '')).strip())
            if not text:
                continue
            segments.append(
                SubtitleSegment(
                    index=index,
                    start=float(item.get('start', 0.0)),
                    end=float(item.get('end', 0.0)),
                    text=text,
                    confidence=max(0.0, min(1.0, float(item.get('avg_logprob', 0.0)))) if item.get('avg_logprob') is not None else result.confidence,
                    source='whisper',
                    metadata=dict(item),
                )
            )
            if progress:
                progress(int(index / max(len(result.segments), 1) * 100), f'Whisper segment {index}')
        return self._post_process_segments(segments, context.similarity_threshold)

    def _extract_hybrid(self, context: ExtractionContext, progress: ProgressCallback | None = None) -> list[SubtitleSegment]:
        ocr_segments = self._extract_ocr(context, progress)
        whisper_segments = self._extract_whisper(context, progress)
        if not ocr_segments:
            return whisper_segments
        if not whisper_segments:
            return ocr_segments

        ocr_score = sum(segment.confidence for segment in ocr_segments) + len(ocr_segments) * 0.05
        whisper_score = sum(segment.confidence for segment in whisper_segments) + len(whisper_segments) * 0.03
        if whisper_score > ocr_score + 0.15:
            return whisper_segments
        if ocr_score > whisper_score + 0.15:
            return ocr_segments
        return self._merge_hybrid(ocr_segments, whisper_segments, context.similarity_threshold)

    def _merge_hybrid(
        self,
        ocr_segments: list[SubtitleSegment],
        whisper_segments: list[SubtitleSegment],
        similarity_threshold: float,
    ) -> list[SubtitleSegment]:
        merged: list[SubtitleSegment] = []
        whisper_index = 0
        for segment in ocr_segments:
            merged.append(segment)
            while whisper_index < len(whisper_segments) and whisper_segments[whisper_index].end <= segment.end:
                whisper_index += 1
        for segment in whisper_segments[whisper_index:]:
            if not merged:
                merged.append(segment)
                continue
            if self._similarity(merged[-1].text, segment.text) < similarity_threshold:
                merged.append(segment)
        return self._reindex(self._post_process_segments(merged, similarity_threshold))

    @staticmethod
    def _crop_frame(frame, roi: tuple[float, float, float, float] | None):
        if not roi:
            return frame
        height, width = frame.shape[:2]
        x, y, w, h = roi
        left = max(0, int(x * width))
        top = max(0, int(y * height))
        right = min(width, int((x + w) * width))
        bottom = min(height, int((y + h) * height))
        return frame[top:bottom, left:right]

    @staticmethod
    def _frame_duration(fps: float) -> float:
        return 1.0 / max(fps, 1.0)

    def _post_process_segments(self, segments: list[SubtitleSegment], similarity_threshold: float) -> list[SubtitleSegment]:
        cleaned: list[SubtitleSegment] = []
        for segment in sorted(segments, key=lambda item: (item.start, item.end)):
            text = self._clean_text(segment.text)
            if not text:
                continue
            if cleaned and self._similarity(cleaned[-1].text, text) >= similarity_threshold:
                cleaned[-1].end = max(cleaned[-1].end, segment.end)
                if len(text) > len(cleaned[-1].text):
                    cleaned[-1].text = text
                cleaned[-1].confidence = max(cleaned[-1].confidence, segment.confidence)
                continue
            segment.text = text
            cleaned.append(segment)
        return self._reindex(cleaned)

    @staticmethod
    def _reindex(segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
        for index, segment in enumerate(segments, start=1):
            segment.index = index
        return segments
