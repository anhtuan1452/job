from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from license_manager import AdminLicenseRegistry, LicenseError, LicenseInfo, generate_admin_keypair


class AdminMainWindow(QMainWindow):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle('License Manager')
        self.registry = AdminLicenseRegistry()
        self.selected_key = ''

        self.customer_edit = QLineEdit()
        self.plan_combo = QComboBox()
        self.plan_combo.addItems(['standard', 'pro', 'enterprise'])
        self.days_spin = QSpinBox()
        self.days_spin.setRange(1, 3650)
        self.days_spin.setValue(365)
        self.notes_edit = QTextEdit()
        self.notes_edit.setFixedHeight(72)

        self.issue_button = QPushButton('Issue Key')
        self.revoke_button = QPushButton('Revoke')
        self.refresh_button = QPushButton('Refresh')
        self.copy_button = QPushButton('Copy Key')
        self.copy_public_key_button = QPushButton('Copy Public Key')
        self.lookup_edit = QLineEdit()
        self.lookup_edit.setPlaceholderText('Paste key to check')
        self.lookup_button = QPushButton('Check Key')

        self.issue_button.clicked.connect(self._issue_key)
        self.revoke_button.clicked.connect(self._revoke_key)
        self.refresh_button.clicked.connect(self._refresh_table)
        self.copy_button.clicked.connect(self._copy_selected_key)
        self.copy_public_key_button.clicked.connect(self._copy_public_key)
        self.lookup_button.clicked.connect(self._lookup_key)

        form_box = QGroupBox('Issue License')
        form = QFormLayout(form_box)
        form.addRow('Customer', self.customer_edit)
        form.addRow('Plan', self.plan_combo)
        form.addRow('Days valid', self.days_spin)
        form.addRow('Notes', self.notes_edit)

        action_row = QHBoxLayout()
        action_row.addWidget(self.issue_button)
        action_row.addWidget(self.copy_button)
        action_row.addWidget(self.copy_public_key_button)
        action_row.addWidget(self.revoke_button)
        action_row.addWidget(self.refresh_button)

        lookup_row = QHBoxLayout()
        lookup_row.addWidget(self.lookup_edit, 1)
        lookup_row.addWidget(self.lookup_button)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(['Key', 'Customer', 'Plan', 'Expires', 'Status', 'Notes', 'Issued'])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(form_box)
        layout.addLayout(action_row)
        layout.addLayout(lookup_row)
        layout.addWidget(self.table, 1)
        self.setCentralWidget(central)
        self.setStatusBar(QStatusBar(self))
        self._refresh_table()

    def _issue_key(self) -> None:
        customer = self.customer_edit.text().strip()
        if not customer:
            QMessageBox.warning(self, 'License Manager', 'Customer name is required.')
            return
        info = self.registry.issue_license(
            customer=customer,
            plan=self.plan_combo.currentText(),
            days_valid=self.days_spin.value(),
            notes=self.notes_edit.toPlainText().strip(),
        )
        QApplication.clipboard().setText(info.key)
        self.statusBar().showMessage('Key issued and copied to clipboard.', 5000)
        self._refresh_table()

    def _revoke_key(self) -> None:
        key = self._current_key()
        if not key:
            QMessageBox.warning(self, 'License Manager', 'Select a key first.')
            return
        self.registry.set_status(key, 'revoked')
        self._refresh_table()

    def _lookup_key(self) -> None:
        key = self.lookup_edit.text().strip()
        if not key:
            QMessageBox.warning(self, 'License Manager', 'Paste a key first.')
            return
        try:
            info = self.registry.validate(key)
            QMessageBox.information(
                self,
                'License Manager',
                f'Valid key for {info.customer}\nPlan: {info.plan}\nExpires: {info.expires_at}',
            )
        except LicenseError as exc:
            QMessageBox.critical(self, 'License Manager', str(exc))
        except Exception as exc:
            QMessageBox.critical(self, 'License Manager', str(exc))

    def _copy_selected_key(self) -> None:
        key = self._current_key()
        if not key:
            return
        QApplication.clipboard().setText(key)
        self.statusBar().showMessage('Key copied to clipboard.', 3000)

    def _copy_public_key(self) -> None:
        _, public_path = generate_admin_keypair()
        QApplication.clipboard().setText(public_path.read_text(encoding='utf-8'))
        self.statusBar().showMessage(f'Public key copied: {public_path}', 5000)

    def _current_key(self) -> str:
        row = self.table.currentRow()
        if row < 0:
            return ''
        item = self.table.item(row, 0)
        return item.text().strip() if item else ''

    def _on_selection_changed(self) -> None:
        self.selected_key = self._current_key()

    def _refresh_table(self) -> None:
        licenses = self.registry.list_licenses()
        self.table.setRowCount(len(licenses))
        for row, info in enumerate(licenses):
            values = [info.key, info.customer, info.plan, info.expires_at, info.status, info.notes, info.issued_at]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column != 5:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, column, item)
