from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np
from paddleocr import PaddleOCR

from ai_subtitle_translator.config import AppConfig
from ai_subtitle_translator.models import SubtitleSegment
from subtitle.processing import merge_consecutive_segments, normalize_text, similarity_score


@dataclass(slots=True)
class OCRFrameResult:
    text: str
    confidence: float
    timestamp: float


class PaddleOCREngine:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._ocr: PaddleOCR | None = None

    @property
    def ocr(self) -> PaddleOCR:
        if self._ocr is None:
            self._ocr = PaddleOCR(use_angle_cls=True, lang=self.config.ocr_language)
        return self._ocr

    @staticmethod
    def _crop_roi(frame: np.ndarray, roi: tuple[float, float, float, float] | None) -> np.ndarray:
        if not roi:
            return frame
        height, width = frame.shape[:2]
        x_ratio, y_ratio, w_ratio, h_ratio = roi
        x = max(0, int(x_ratio * width))
        y = max(0, int(y_ratio * height))
        roi_width = max(1, int(w_ratio * width))
        roi_height = max(1, int(h_ratio * height))
        return frame[y : y + roi_height, x : x + roi_width]

    def extract_frame_text(self, frame: np.ndarray, roi: tuple[float, float, float, float] | None = None) -> OCRFrameResult:
        cropped = self._crop_roi(frame, roi)
        if cropped.size == 0:
            return OCRFrameResult(text='', confidence=0.0, timestamp=0.0)
        result = self.ocr.ocr(cropped, cls=True)
        detections: list[str] = []
        confidence_values: list[float] = []
        for line in result[0] if result else []:
            if not line or len(line) < 2:
                continue
            box, payload = line[0], line[1]
            if not payload:
                continue
            text = str(payload[0]).strip()
            confidence = float(payload[1]) if len(payload) > 1 else 0.0
            if confidence >= self.config.ocr_confidence_threshold and text:
                detections.append(text)
                confidence_values.append(confidence)
        combined = normalize_text('\n'.join(detections))
        average_confidence = float(sum(confidence_values) / len(confidence_values)) if confidence_values else 0.0
        return OCRFrameResult(text=combined, confidence=average_confidence, timestamp=0.0)

    def extract_subtitles(
        self,
        video_path: str | Path,
        roi: tuple[float, float, float, float] | None = None,
        frame_step: int | None = None,
        progress_callback=None,
    ) -> list[SubtitleSegment]:
        capture = cv2.VideoCapture(str(video_path))
        if not capture.isOpened():
            raise RuntimeError(f'Unable to open video: {video_path}')
        fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
        total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        step = max(1, frame_step or self.config.video_frame_step)
        gap_seconds = self.config.subtitle_gap_seconds
        similarity_threshold = self.config.subtitle_similarity_threshold
        segments: list[SubtitleSegment] = []
        active_text: str | None = None
        active_start = 0.0
        last_seen = 0.0
        best_confidence = 0.0
        previous_timestamp = 0.0

        for frame_index in range(0, total_frames, step):
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
            success, frame = capture.read()
            if not success:
                continue
            timestamp = frame_index / fps
            frame_result = self.extract_frame_text(frame, roi=roi)
            frame_text = frame_result.text
            if progress_callback and total_frames:
                progress_callback(int(frame_index / max(total_frames, 1) * 100), timestamp, frame_text)
            if not frame_text:
                if active_text and timestamp - last_seen > gap_seconds:
                    segments.append(
                        SubtitleSegment(
                            index=len(segments) + 1,
                            start=active_start,
                            end=max(last_seen + (step / fps), active_start + 0.1),
                            text=active_text,
                            confidence=best_confidence,
                            source='ocr',
                        )
                    )
                    active_text = None
                previous_timestamp = timestamp
                continue
            if active_text is None:
                active_text = frame_text
                active_start = timestamp
                last_seen = timestamp
                best_confidence = frame_result.confidence
            elif similarity_score(active_text, frame_text) >= similarity_threshold:
                active_text = frame_text if len(frame_text) > len(active_text) else active_text
                last_seen = timestamp
                best_confidence = max(best_confidence, frame_result.confidence)
            else:
                segments.append(
                    SubtitleSegment(
                        index=len(segments) + 1,
                        start=active_start,
                        end=max(last_seen + (step / fps), active_start + 0.1),
                        text=active_text,
                        confidence=best_confidence,
                        source='ocr',
                    )
                )
                active_text = frame_text
                active_start = timestamp
                last_seen = timestamp
                best_confidence = frame_result.confidence
            previous_timestamp = timestamp

        if active_text:
            segments.append(
                SubtitleSegment(
                    index=len(segments) + 1,
                    start=active_start,
                    end=max(last_seen + (step / max(fps, 1.0)), active_start + 0.1),
                    text=active_text,
                    confidence=best_confidence,
                    source='ocr',
                )
            )

        capture.release()
        return merge_consecutive_segments(segments)
