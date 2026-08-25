"""Accesso e creazione dei profili locali."""

from typing import Optional

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QVBoxLayout,
)

from core.errors import AppError
from data.auth import AuthService, LocalUser


class LoginDialog(QDialog):
    def __init__(self, auth: AuthService) -> None:
        super().__init__()
        self.auth = auth
        self.user: Optional[LocalUser] = None
        self.username = QComboBox()
        self.username.setEditable(True)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.setWindowTitle("Accesso - Gestionale Finanziario v3")
        self.setMinimumWidth(390)
        self._build()
        self._reload()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        title = QLabel("Gestionale Finanziario v3")
        title.setObjectName("Title")
        layout.addWidget(title)
        layout.addWidget(QLabel("I profili locali mantengono database finanziari separati."))
        form = QFormLayout()
        form.addRow("Profilo", self.username)
        form.addRow("Password", self.password)
        layout.addLayout(form)
        create = QPushButton("Crea nuovo profilo")
        create.clicked.connect(self._create)
        layout.addWidget(create)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Accedi")
        buttons.accepted.connect(self._login)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _reload(self) -> None:
        current = self.username.currentText()
        self.username.clear()
        self.username.addItems(self.auth.list_usernames())
        if current:
            self.username.setCurrentText(current)

    def _login(self) -> None:
        try:
            self.user = self.auth.authenticate(self.username.currentText(), self.password.text())
            self.accept()
        except AppError as exc:
            QMessageBox.warning(self, "Accesso negato", str(exc))

    def _create(self) -> None:
        username = self.username.currentText().strip()
        password = self.password.text()
        try:
            self.user = self.auth.create_user(username, password)
            QMessageBox.information(self, "Profilo creato", "Profilo creato. Ora puoi accedere.")
            self._reload()
            self.username.setCurrentText(self.user.username)
        except AppError as exc:
            QMessageBox.warning(self, "Profilo non creato", str(exc))
