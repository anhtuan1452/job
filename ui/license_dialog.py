from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from license_manager import LicenseError, UserLicenseStore


class LicenseDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle('Activate License')
        self.store = UserLicenseStore()
        self.license_info = self.store.load()

        self.current_status = QLabel(self._status_text())
        self.key_edit = QLineEdit()
        self.key_edit.setPlaceholderText('AISL1....')
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)

        self.activate_button = QPushButton('Activate')
        self.clear_button = QPushButton('Clear')
        self.close_button = QPushButton('Close')
        self.activate_button.clicked.connect(self._activate)
        self.clear_button.clicked.connect(self._clear)
        self.close_button.clicked.connect(self.reject)

        form = QFormLayout()
        form.addRow('License status', self.current_status)
        form.addRow('License key', self.key_edit)

        actions = QHBoxLayout()
        actions.addWidget(self.clear_button)
        actions.addStretch(1)
        actions.addWidget(self.close_button)
        actions.addWidget(self.activate_button)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(actions)
        self.setMinimumWidth(520)

    def _status_text(self) -> str:
        if self.license_info is None:
            return 'No local license found'
        expiry = self.license_info.expires_at or 'no expiry'
        return f'{self.license_info.customer} | {self.license_info.status} | expires {expiry}'

    def _refresh_status(self) -> None:
        self.license_info = self.store.load()
        self.current_status.setText(self._status_text())

    def _activate(self) -> None:
        key = self.key_edit.text().strip()
        if not key:
            QMessageBox.warning(self, 'AI Subtitle Translator', 'Paste a license key first.')
            return
        try:
            info = self.store.activate(key)
        except LicenseError as exc:
            QMessageBox.critical(self, 'AI Subtitle Translator', str(exc))
            return
        self.license_info = info
        self.current_status.setText(self._status_text())
        QMessageBox.information(self, 'AI Subtitle Translator', 'License activated on this machine.')
        self.accept()

    def _clear(self) -> None:
        self.store.clear()
        self.key_edit.clear()
        self._refresh_status()
