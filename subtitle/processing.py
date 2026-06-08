from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Iterable

from rapidfuzz import fuzz

from ai_subtitle_translator.models import SubtitleSegment


_WHITESPACE_RE = re.compile(r'\s+')


@dataclass(slots=True)
class SubtitleDetection:
    text: str
    confidence: float


def normalize_text(text: str) -> str:
    text = text.replace('\r', '\n')
    lines = [line.strip() for line in text.split('\n')]
    lines = [line for line in lines if line]
    text = '\n'.join(lines)
    text = _WHITESPACE_RE.sub(' ', text)
    return text.strip()


def similarity_score(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    return fuzz.ratio(normalize_text(left), normalize_text(right)) / 100.0


def merge_consecutive_segments(segments: Iterable[SubtitleSegment], similarity_threshold: float = 0.92) -> list[SubtitleSegment]:
    merged: list[SubtitleSegment] = []
    for segment in segments:
        cleaned = replace(segment)
        cleaned.text = normalize_text(cleaned.text)
        if not cleaned.text:
            continue
        if merged and similarity_score(merged[-1].text, cleaned.text) >= similarity_threshold:
            merged[-1].end = max(merged[-1].end, cleaned.end)
            if cleaned.confidence > merged[-1].confidence:
                merged[-1].confidence = cleaned.confidence
            if len(cleaned.text) > len(merged[-1].text):
                merged[-1].text = cleaned.text
            continue
        cleaned.index = len(merged) + 1
        merged.append(cleaned)
    return merged


def close_gap(start: float, end: float, gap: float) -> float:
    return max(start, end + gap)
