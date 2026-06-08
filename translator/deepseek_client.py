from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict
from typing import Callable, Iterable

import requests

from ai_subtitle_translator.models import SubtitleSegment

logger = logging.getLogger(__name__)
ProgressCallback = Callable[[int, str], None]


class DeepSeekTranslator:
    def __init__(
        self,
        api_key: str,
        base_url: str = 'https://api.deepseek.com',
        model: str = 'deepseek-chat',
        temperature: float = 0.2,
        batch_size: int = 10,
        timeout: int = 90,
    ) -> None:
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip('/')
        self.model = model
        self.temperature = temperature
        self.batch_size = max(1, batch_size)
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise RuntimeError('DeepSeek API key is missing.')
        return {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
        }

    def translate_texts(self, texts: list[str], retries: int = 3) -> list[str]:
        if not texts:
            return []
        prompt = (
            'Translate the following subtitle lines into natural Vietnamese. '
            'Return only valid JSON in this exact format: {"translations": ["...", "..."]}. '
            'Preserve meaning, punctuation, and line count. Do not add explanations.\n\n'
            f'{json.dumps(texts, ensure_ascii=False)}'
        )
        payload = {
            'model': self.model,
            'temperature': self.temperature,
            'messages': [
                {'role': 'system', 'content': 'You are a precise subtitle translator.'},
                {'role': 'user', 'content': prompt},
            ],
        }
        endpoint = f'{self.base_url}/chat/completions'
        last_error: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                response = requests.post(endpoint, headers=self._headers(), json=payload, timeout=self.timeout)
                response.raise_for_status()
                data = response.json()
                content = data['choices'][0]['message']['content'].strip()
                
                # Bỏ qua các block markdown nếu mô hình Omni trả về
                if content.startswith('```'):
                    lines = content.split('\n')
                    if lines[0].startswith('```'):
                        lines = lines[1:]
                    if lines and lines[-1].startswith('```'):
                        lines = lines[:-1]
                    content = '\n'.join(lines).strip()
                
                parsed = json.loads(content)
                translations = parsed.get('translations', [])
                if len(translations) != len(texts):
                    raise RuntimeError('DeepSeek returned an unexpected translation count.')
                return [str(item).strip() for item in translations]
            except Exception as exc:
                last_error = exc
                logger.warning('DeepSeek translation failed on attempt %s/%s: %s', attempt, retries, exc)
                if attempt < retries:
                    time.sleep(1.5 * attempt)
        raise RuntimeError(f'DeepSeek translation failed after {retries} attempts: {last_error}')

    def translate_segments(
        self,
        segments: Iterable[SubtitleSegment],
        progress: ProgressCallback | None = None,
    ) -> list[SubtitleSegment]:
        segment_list = list(segments)
        if not segment_list:
            return []

        translated: list[SubtitleSegment] = []
        for batch_index in range(0, len(segment_list), self.batch_size):
            batch = segment_list[batch_index:batch_index + self.batch_size]
            translated_texts = self.translate_texts([segment.text for segment in batch])
            for segment, translation in zip(batch, translated_texts, strict=True):
                translated.append(
                    SubtitleSegment(
                        index=segment.index,
                        start=segment.start,
                        end=segment.end,
                        text=segment.text,
                        translated_text=translation,
                        confidence=segment.confidence,
                        source=segment.source,
                        metadata=segment.metadata,
                    )
                )
            if progress:
                progress(int(min(len(translated), len(segment_list)) / len(segment_list) * 100), 'Translating subtitles')
        return translated
