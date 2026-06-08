from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class OCRResult:
    text: str
    confidence: float
    raw: list[Any]


class PaddleOCREngine:
    def __init__(self, language: str = 'en') -> None:
        self.language = language
        self._ocr = None

    def _load(self):
        if self._ocr is not None:
            return self._ocr
        try:
            from paddleocr import PaddleOCR
        except Exception as exc:  # pragma: no cover - import guard
            raise RuntimeError('PaddleOCR is not installed or failed to import.') from exc
        try:
            self._ocr = PaddleOCR(
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=True,
                lang=self.language,
                enable_mkldnn=False,
            )
        except (TypeError, ValueError):
            self._ocr = PaddleOCR(use_angle_cls=True, lang=self.language)
        return self._ocr

    @staticmethod
    def _normalize_text(lines: list[str]) -> str:
        return '\n'.join(line.strip() for line in lines if line.strip()).strip()

    @staticmethod
    def _extract_lines(raw: Any) -> tuple[list[str], list[float]]:
        lines: list[str] = []
        confidences: list[float] = []

        if isinstance(raw, list) and raw and isinstance(raw[0], dict):
            for page in raw:
                texts = page.get('rec_texts') or []
                scores = page.get('rec_scores') or []
                for index, text_value in enumerate(texts):
                    text = str(text_value).strip()
                    if not text:
                        continue
                    lines.append(text)
                    try:
                        confidences.append(float(scores[index]))
                    except (IndexError, TypeError, ValueError):
                        pass
            return lines, confidences

        if raw:
            if isinstance(raw, list) and raw and isinstance(raw[0], list) and raw[0] and isinstance(raw[0][0], list):
                candidates = raw[0]
            else:
                candidates = raw
            for item in candidates or []:
                try:
                    text = item[1][0].strip()
                    confidence = float(item[1][1])
                except Exception:
                    continue
                if text:
                    lines.append(text)
                    confidences.append(confidence)
        return lines, confidences

    def recognize(self, image: np.ndarray) -> OCRResult:
        ocr = self._load()
        if image is None or image.size == 0:
            return OCRResult(text='', confidence=0.0, raw=[])

        if image.ndim == 3 and image.shape[2] == 3:
            rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        else:
            rgb = image

        predict = getattr(ocr, 'predict', None)
        raw = predict(rgb) if callable(predict) else ocr.ocr(rgb)
        lines, confidences = self._extract_lines(raw)
        text = self._normalize_text(lines)
        confidence = float(np.mean(confidences)) if confidences else 0.0
        return OCRResult(text=text, confidence=confidence, raw=raw if isinstance(raw, list) else [raw])
