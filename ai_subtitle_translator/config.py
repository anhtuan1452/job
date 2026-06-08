from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class AppConfig:
    video_frame_step: int = 15
    ocr_language: str = 'en'
    ocr_confidence_threshold: float = 0.45
    subtitle_similarity_threshold: float = 0.90
    subtitle_gap_seconds: float = 0.7
    extraction_start_seconds: float = 0.0
    extraction_end_seconds: float = 0.0
    deepseek_api_key: str = ''
    deepseek_model: str = 'deepseek-chat'
    deepseek_base_url: str = 'https://api.deepseek.com'
    deepseek_temperature: float = 0.2
    deepseek_batch_size: int = 10
    tts_api_key: str = ''
    tts_base_url: str = 'https://api.openai.com/v1'
    tts_model: str = 'tts-1'
    tts_voice: str = 'alloy'
    whisper_model: str = 'base'
    whisper_device: str = 'auto'
    bilingual_export: bool = False
    output_directory: str = ''
    ffmpeg_path: str = 'ffmpeg'
    update_download_url: str = ''
    cache_enabled: bool = True
    last_video_path: str = ''
    last_project_path: str = ''
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def storage_dir(self) -> Path:
        return Path.home() / '.ai_subtitle_translator'

    @property
    def config_path(self) -> Path:
        return self.storage_dir / 'config.json'

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop('storage_dir', None)
        payload.pop('config_path', None)
        return payload

    def save(self) -> None:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps(self.to_dict(), indent=2), encoding='utf-8')

    @classmethod
    def load(cls) -> 'AppConfig':
        instance = cls()
        env_key = os.getenv('DEEPSEEK_API_KEY', '').strip()
        if env_key:
            instance.deepseek_api_key = env_key
        if instance.config_path.exists():
            raw = json.loads(instance.config_path.read_text(encoding='utf-8'))
            for key, value in raw.items():
                if hasattr(instance, key):
                    setattr(instance, key, value)
                else:
                    instance.extra[key] = value
        if not instance.deepseek_api_key:
            instance.deepseek_api_key = os.getenv('DEEPSEEK_API_KEY', '').strip()
        return instance
