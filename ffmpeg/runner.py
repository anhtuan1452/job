from __future__ import annotations

import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


class FFmpegService:
    def __init__(self, ffmpeg_path: str = 'ffmpeg') -> None:
        self.ffmpeg_path = ffmpeg_path

    @staticmethod
    def _escape_filter_path(path: Path) -> str:
        normalized = path.resolve().as_posix()
        if ':' in normalized:
            drive, remainder = normalized.split(':', 1)
            normalized = f'{drive}\\:{remainder}'
        return normalized.replace("'", "\\'")

    def build_burn_command(self, input_video: str | Path, subtitle_file: str | Path, output_video: str | Path) -> list[str]:
        input_path = Path(input_video)
        subtitle_path = Path(subtitle_file)
        output_path = Path(output_video)
        subtitles_filter = f"subtitles='{self._escape_filter_path(subtitle_path)}'"
        return [
            self.ffmpeg_path,
            '-y',
            '-i',
            str(input_path),
            '-vf',
            subtitles_filter,
            '-c:a',
            'copy',
            str(output_path),
        ]

    def burn_subtitles(self, input_video: str | Path, subtitle_file: str | Path, output_video: str | Path) -> None:
        command = self.build_burn_command(input_video, subtitle_file, output_video)
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr.strip() or 'FFmpeg failed to burn subtitles.')
        logger.info('FFmpeg completed successfully: %s', output_video)

    def build_voiceover_command(
        self,
        input_video: str | Path,
        voice_files: list[tuple[float, str | Path]],
        output_video: str | Path,
        keep_original_audio: bool = True,
    ) -> list[str]:
        if not voice_files:
            raise RuntimeError('No voice files to mix.')

        command = [self.ffmpeg_path, '-y', '-i', str(input_video)]
        for _, voice_file in voice_files:
            command.extend(['-i', str(voice_file)])

        filter_parts: list[str] = []
        delayed_labels: list[str] = []
        for index, (start_seconds, _) in enumerate(voice_files, start=1):
            delay_ms = max(0, int(start_seconds * 1000))
            label = f'v{index}'
            filter_parts.append(f'[{index}:a]adelay={delay_ms}|{delay_ms},volume=1.0[{label}]')
            delayed_labels.append(f'[{label}]')

        mix_inputs = delayed_labels
        if keep_original_audio:
            mix_inputs = ['[0:a]'] + mix_inputs
        filter_parts.append(''.join(mix_inputs) + f'amix=inputs={len(mix_inputs)}:duration=longest:dropout_transition=0[aout]')

        command.extend(
            [
                '-filter_complex',
                ';'.join(filter_parts),
                '-map',
                '0:v',
                '-map',
                '[aout]',
                '-c:v',
                'copy',
                '-c:a',
                'aac',
                '-shortest',
                str(output_video),
            ]
        )
        return command

    def mix_voiceover(
        self,
        input_video: str | Path,
        voice_files: list[tuple[float, str | Path]],
        output_video: str | Path,
        keep_original_audio: bool = True,
    ) -> None:
        command = self.build_voiceover_command(input_video, voice_files, output_video, keep_original_audio)
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr.strip() or 'FFmpeg failed to mix voiceover.')
        logger.info('FFmpeg voiceover completed successfully: %s', output_video)
