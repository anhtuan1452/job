import sys

# Patch paddlex dependency checker
try:
    import paddlex.utils.deps
    paddlex.utils.deps.require_deps = lambda *args, **kwargs: None
    paddlex.utils.deps.is_dep_available = lambda *args, **kwargs: True
    paddlex.utils.deps.require_extra = lambda *args, **kwargs: None
    print("Paddlex deps patched!")
except ImportError:
    pass

from ai_subtitle_translator.config import AppConfig
from ocr.paddle_ocr_engine import PaddleOCREngine
import cv2
import numpy as np

config = AppConfig()
engine = PaddleOCREngine(config)

# Run a test
img = np.zeros((100, 100, 3), dtype=np.uint8)
res = engine.extract_frame_text(img)
print(res)
