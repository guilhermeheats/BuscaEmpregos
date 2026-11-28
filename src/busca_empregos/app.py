"""Ponto de entrada da aplicação desktop BuscaEmpregos."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QDialog

from busca_empregos.models import default_data_dir
from busca_empregos.storage.crypto import ENV_DB_KEY, get_keyring_key
from busca_empregos.storage.database import Database
from busca_empregos.ui.main_window import MainWindow
from busca_empregos.ui.theme import APP_STYLESHEET
from busca_empregos.ui.widgets.unlock_dialog import UnlockDatabaseDialog


def _open_encrypted_database(db_path: Path | None = None) -> Database | None:
    target = db_path or (default_data_dir() / "busca_empregos.db")
    target.parent.mkdir(parents=True, exist_ok=True)

    for candidate in (os.environ.get(ENV_DB_KEY), get_keyring_key()):
        if candidate:
            try:
                return Database(target, key=candidate)
            except Exception:
                continue

    dlg = UnlockDatabaseDialog(target)
    if dlg.exec() == QDialog.DialogCode.Accepted and dlg.opened_db is not None:
        return dlg.opened_db
    return None


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("BuscaEmpregos")
    app.setStyleSheet(APP_STYLESHEET)

    db = _open_encrypted_database()
    if db is None:
        return 0

    window = MainWindow(db=db)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
