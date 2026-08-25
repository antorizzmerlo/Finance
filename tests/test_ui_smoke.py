"""Smoke test della composizione Qt completa."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.bootstrap import AppContainer
from ui.shell.main_window import MainWindow


def test_main_window_builds_all_pages(tmp_path: Path) -> None:
    """Controlla che shell e undici pagine si costruiscano senza errori Qt."""

    app = QApplication.instance() or QApplication([])
    container = AppContainer(tmp_path / "ui_smoke.db")
    window = MainWindow(container)
    try:
        assert window.stack.count() == 11
        assert window.windowTitle().startswith("Gestionale Finanziario")
    finally:
        window.close()
        container.close()
        app.processEvents()
