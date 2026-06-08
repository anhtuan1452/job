from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Iterable

from ai_subtitle_translator.models import SubtitleSegment


class SubtitleCache:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else Path.home() / '.ai_subtitle_translator' / 'cache.sqlite3'
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                '''
                CREATE TABLE IF NOT EXISTS subtitle_cache (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    video_path TEXT NOT NULL,
                    roi_hash TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    srt_path TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(video_path, roi_hash, mode)
                )
                '''
            )
            connection.execute(
                '''
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                '''
            )
            connection.commit()

    @staticmethod
    def hash_roi(roi: tuple[float, float, float, float] | None) -> str:
        if not roi:
            return 'full-frame'
        payload = json.dumps([round(value, 6) for value in roi])
        return hashlib.sha1(payload.encode('utf-8')).hexdigest()

    @staticmethod
    def hash_segments(segments: Iterable[SubtitleSegment]) -> str:
        payload = json.dumps([asdict(segment) for segment in segments], ensure_ascii=False, sort_keys=True)
        return hashlib.sha1(payload.encode('utf-8')).hexdigest()

    def get_cached_output(self, video_path: str, roi: tuple[float, float, float, float] | None, mode: str) -> str | None:
        roi_hash = self.hash_roi(roi)
        with self._connect() as connection:
            row = connection.execute(
                'SELECT srt_path FROM subtitle_cache WHERE video_path = ? AND roi_hash = ? AND mode = ?',
                (video_path, roi_hash, mode),
            ).fetchone()
            return row['srt_path'] if row else None

    def store_cached_output(
        self,
        video_path: str,
        roi: tuple[float, float, float, float] | None,
        mode: str,
        segments: Iterable[SubtitleSegment],
        srt_path: str,
    ) -> None:
        roi_hash = self.hash_roi(roi)
        content_hash = self.hash_segments(segments)
        with self._connect() as connection:
            connection.execute(
                '''
                INSERT INTO subtitle_cache(video_path, roi_hash, mode, content_hash, srt_path)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(video_path, roi_hash, mode) DO UPDATE SET
                    content_hash = excluded.content_hash,
                    srt_path = excluded.srt_path,
                    created_at = CURRENT_TIMESTAMP
                ''',
                (video_path, roi_hash, mode, content_hash, srt_path),
            )
            connection.commit()
