"""Entry point dell'app desktop."""

import sys

from PySide6.QtWidgets import QApplication

from app.bootstrap import AppContainer
from app.settings import APP_NAME, DATA_DIRECTORY, PROFILES_PATH
from data.auth import AuthService
from ui.auth_dialog import LoginDialog
from ui.shell.main_window import MainWindow
from ui.theme.style import APP_STYLE


def main() -> int:
    """Avvia l'app PySide6."""

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(APP_STYLE)

    auth = AuthService(PROFILES_PATH, DATA_DIRECTORY)
    login = LoginDialog(auth)
    if login.exec() != LoginDialog.Accepted or login.user is None:
        return 0

    container = AppContainer(login.user.database_path)
    window = MainWindow(container)
    window.setWindowTitle(f"{APP_NAME} - {login.user.username}")
    window.show()

    try:
        return app.exec()
    finally:
        container.close()


if __name__ == "__main__":
    raise SystemExit(main())
