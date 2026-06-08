from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


class VideoFrameReader:
    def __init__(self, video_path: str | Path) -> None:
        self.video_path = str(video_path)
        self.capture = cv2.VideoCapture(self.video_path)
        if not self.capture.isOpened():
            raise RuntimeError(f'Unable to open video: {video_path}')

    def release(self) -> None:
        self.capture.release()

    @property
    def fps(self) -> float:
        return float(self.capture.get(cv2.CAP_PROP_FPS) or 25.0)

    @property
    def frame_count(self) -> int:
        return int(self.capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    @property
    def duration(self) -> float:
        return self.frame_count / max(self.fps, 1.0)

    def frame_at(self, frame_index: int) -> np.ndarray:
        self.capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        success, frame = self.capture.read()
        if not success:
            raise RuntimeError(f'Unable to read frame {frame_index}')
        return frame
