from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from ai_subtitle_translator.logging_config import configure_logging
from ui import AdminMainWindow


def main() -> int:
    configure_logging()
    app = QApplication(sys.argv)
    app.setApplicationName('AI Subtitle Translator Admin')
    app.setOrganizationName('AI Subtitle Translator')
    app.setStyle('Fusion')

    window = AdminMainWindow()
    window.resize(1400, 900)
    window.show()
    return app.exec()
