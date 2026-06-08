from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class WhisperResult:
    text: str
    confidence: float
    segments: list[dict[str, Any]]


class WhisperSpeechEngine:
    def __init__(self, model_name: str = 'base', device: str = 'auto') -> None:
        self.model_name = model_name
        self.device = device
        self._model = None

    def _load(self):
        if self._model is not None:
            return self._model
        try:
            import whisper
        except Exception as exc:  # pragma: no cover - import guard
            raise RuntimeError('openai-whisper is not installed or failed to import.') from exc
        self._model = whisper.load_model(self.model_name)
        return self._model

    def transcribe(self, video_path: str | Path) -> WhisperResult:
        model = self._load()
        options: dict[str, Any] = {'fp16': False}
        if self.device != 'auto':
            options['device'] = self.device
        result = model.transcribe(str(video_path), **options)
        text = (result.get('text') or '').strip()
        segments = list(result.get('segments') or [])
        confidence_scores = [float(segment.get('avg_logprob', 0.0)) for segment in segments]
        confidence = max(0.0, min(1.0, (sum(confidence_scores) / len(confidence_scores) + 5.0) / 5.0)) if confidence_scores else 0.0
        return WhisperResult(text=text, confidence=confidence, segments=segments)
