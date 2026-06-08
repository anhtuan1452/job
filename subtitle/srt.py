from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Iterable

from ai_subtitle_translator.models import SubtitleSegment


class SRTFormatter:
    @staticmethod
    def format_timestamp(value: float | timedelta) -> str:
        if isinstance(value, timedelta):
            total_seconds = value.total_seconds()
        else:
            total_seconds = float(value)
        milliseconds = int(round((total_seconds - int(total_seconds)) * 1000))
        total_seconds = int(total_seconds)
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f'{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}'

    @classmethod
    def to_srt(cls, segments: Iterable[SubtitleSegment], bilingual: bool = False) -> str:
        blocks: list[str] = []
        for index, segment in enumerate(segments, start=1):
            text = segment.display_text(bilingual=bilingual).strip()
            if not text:
                continue
            blocks.append(
                '\n'.join(
                    [
                        str(index),
                        f'{cls.format_timestamp(segment.start)} --> {cls.format_timestamp(segment.end)}',
                        text,
                    ]
                )
            )
        return '\n\n'.join(blocks) + ('\n' if blocks else '')

    @classmethod
    def save(cls, segments: Iterable[SubtitleSegment], output_path: str | Path, bilingual: bool = False) -> Path:
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(cls.to_srt(segments, bilingual=bilingual), encoding='utf-8')
        return output
