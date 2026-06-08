from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any


@dataclass(slots=True)
class SubtitleSegment:
    index: int
    start: float
    end: float
    text: str
    translated_text: str = ''
    confidence: float = 0.0
    source: str = 'ocr'
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def start_timedelta(self) -> timedelta:
        return timedelta(seconds=max(self.start, 0.0))

    @property
    def end_timedelta(self) -> timedelta:
        return timedelta(seconds=max(self.end, 0.0))

    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def display_text(self, bilingual: bool = False) -> str:
        if bilingual and self.translated_text:
            return f'{self.text}\n{self.translated_text}'.strip()
        return self.translated_text or self.text
