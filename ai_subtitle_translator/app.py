from __future__ import annotations

import sys
from pathlib import Path

# Cấu hình logging cơ bản trước tiên để bắt mọi lỗi import
from ai_subtitle_translator.logging_config import configure_logging
configure_logging()

def show_critical_error(tb_text: str):
    # Ghi ra file để debug khi chạy EXE (không có console)
    try:
        err_path = Path.home() / '.ai_subtitle_translator' / 'startup_error.txt'
        err_path.parent.mkdir(parents=True, exist_ok=True)
        err_path.write_text(tb_text, encoding='utf-8')
    except Exception:
        pass

    try:
        from PyQt6.QtWidgets import QApplication, QMessageBox
        if not QApplication.instance():
            app = QApplication(sys.argv)
        else:
            app = QApplication.instance()
        QMessageBox.critical(None, 'Startup Error', f'Fatal Error during startup:\n\n{tb_text[:2000]}')
    except Exception:
        pass

try:
    # Hack để bỏ qua cơ chế check version bằng metadata của PaddleX (vì Nuitka không copy metadata của thư viện)
    try:
        import paddlex.utils.deps
        paddlex.utils.deps.require_deps = lambda *args, **kwargs: None
        paddlex.utils.deps.is_dep_available = lambda *args, **kwargs: True
        paddlex.utils.deps.require_extra = lambda *args, **kwargs: None
    except Exception:
        pass

    from PyQt6.QtWidgets import QApplication, QDialog
    from ai_subtitle_translator.config import AppConfig
    from license_manager import LicenseInfo
    from ui import LicenseDialog
    from ui.main_window import MainWindow

    def main() -> int:
        app = QApplication(sys.argv)
        app.setApplicationName('AI Subtitle Translator')
        app.setOrganizationName('AI Subtitle Translator')
        app.setStyle('Fusion')

        config = AppConfig.load()

        # Kiểm tra license hiện tại
        license_dialog = LicenseDialog()
        license_info: LicenseInfo | None = license_dialog.license_info

        # Nếu chưa có hoặc hết hạn → mở dialog để activate
        if license_info is None or not license_info.is_valid():
            if license_dialog.exec() != QDialog.DialogCode.Accepted:
                return 0
            license_info = license_dialog.license_info

        window = MainWindow(config=config, license_info=license_info)
        window.resize(1600, 960)
        window.show()

        return app.exec()

except Exception as global_exc:
    import traceback
    tb = traceback.format_exc()
    print(tb, flush=True)
    show_critical_error(tb)
    def main() -> int:
        return 1


