from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable

import requests

from ai_subtitle_translator.models import SubtitleSegment

ProgressCallback = Callable[[int, str], None]


class TextToSpeechClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = 'https://api.openai.com/v1',
        model: str = 'tts-1',
        voice: str = 'alloy',
        timeout: int = 120,
    ) -> None:
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip('/')
        self.model = model.strip() or 'tts-1'
        self.voice = voice.strip() or 'alloy'
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise RuntimeError('TTS API key is missing.')
        return {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
        }

    def synthesize_to_file(self, text: str, output_path: str | Path) -> Path:
        payload = {
            'model': self.model,
            'voice': self.voice,
            'input': text,
            'response_format': 'mp3',
        }
        response = requests.post(
            f'{self.base_url}/audio/speech',
            headers=self._headers(),
            json=payload,
            timeout=self.timeout,
        )
        response.raise_for_status()
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(response.content)
        return output

    def synthesize_segments(
        self,
        segments: Iterable[SubtitleSegment],
        output_dir: str | Path,
        progress: ProgressCallback | None = None,
    ) -> list[tuple[SubtitleSegment, Path]]:
        segment_list = [segment for segment in segments if (segment.translated_text or segment.text).strip()]
        if not segment_list:
            return []
        output_root = Path(output_dir)
        results: list[tuple[SubtitleSegment, Path]] = []
        for index, segment in enumerate(segment_list, start=1):
            text = (segment.translated_text or segment.text).strip()
            output_path = output_root / f'voice_{segment.index:04d}.mp3'
            results.append((segment, self.synthesize_to_file(text, output_path)))
            if progress:
                progress(int(index / len(segment_list) * 70), f'TTS voice {index}/{len(segment_list)}')
        return results
