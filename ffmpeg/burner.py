from __future__ import annotations

import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


class FFmpegBurner:
    @staticmethod
    def escape_path(path: str | Path) -> str:
        value = str(path).replace('\\', '/').replace(':', '\\:')
        return value

    def build_command(self, input_video: str | Path, srt_path: str | Path, output_video: str | Path, ffmpeg_path: str = 'ffmpeg') -> list[str]:
        subtitle_filter = f"subtitles='{self.escape_path(srt_path)}'"
        return [
            ffmpeg_path,
            '-y',
            '-i',
            str(input_video),
            '-vf',
            subtitle_filter,
            '-c:a',
            'copy',
            str(output_video),
        ]

    def burn(self, input_video: str | Path, srt_path: str | Path, output_video: str | Path, ffmpeg_path: str = 'ffmpeg') -> subprocess.CompletedProcess[str]:
        command = self.build_command(input_video, srt_path, output_video, ffmpeg_path=ffmpeg_path)
        logger.info('Running FFmpeg command: %s', ' '.join(command))
        return subprocess.run(command, capture_output=True, text=True, check=False)
