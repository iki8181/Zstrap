# -*- coding: utf-8 -*-
"""Application entry point. The watcher mode is dispatched before Qt is imported."""
import sys


def main():
    # watcher mode runs as a small background process and must not pull in Qt
    if len(sys.argv) >= 3 and sys.argv[1].lstrip("-").lower() == "watcher":
        from .core.integrations import run_watcher
        run_watcher(sys.argv[2])
        sys.exit(0)

    from PySide6.QtWidgets import QApplication
    from .core.config import APP_NAME, log
    from .core.system import LaunchSettings
    from .ui.theme import QSS, app_icon
    from .ui.dialogs import LaunchDialog
    from .ui.main_window import Main
    import traceback

    try:
        ls = LaunchSettings(sys.argv[1:])
        app = QApplication(sys.argv)
        app.setApplicationName(APP_NAME)
        app.setApplicationDisplayName(APP_NAME)
        app.setWindowIcon(app_icon())
        app.setStyleSheet(QSS)
        app.setQuitOnLastWindowClosed(False)
        if (ls.uri or ls.version or ls.active("player") or ls.active("nolaunch")) and not ls.active("menu"):
            dlg = LaunchDialog(_load_settings(), ls)
            dlg.show()
            app.exec()
            return
        w = Main()
        w.show()
        sys.exit(app.exec())
    except Exception:
        log(traceback.format_exc())
        raise


def _load_settings():
    from .core.config import load_settings
    return load_settings()
