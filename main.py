"""VPN Allocation Software V3 — entry point."""
import sys
import traceback

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

import config
from database.connection import Database
from database.schema import init_db
from design.theme import KEY_MODE, theme
from services.settings_service import THEME_KEY, SettingsService
from ui.main_window import MainWindow
from ui.styles import apply_theme


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setOrganizationName(config.COMPANY_NAME)
    app.setStyle("Fusion")
    _set_taskbar_identity()
    from components.branding import app_icon
    app.setWindowIcon(app_icon())
    asset_dir = config.get_data_dir() / "ui"
    apply_theme(app, None, asset_dir)

    from database.shared import SharedDatabaseError, open_database
    try:
        db = open_database()  # shared online database if set up, else this PC's own file
        init_db(db)           # safety copy is taken before any schema migration
    except SharedDatabaseError as exc:
        QMessageBox.critical(None, config.APP_NAME,
                             f"{exc}\n\nThis PC has no saved copy of the shared bookings yet, so it needs "
                             "the internet the first time. Please connect to the internet and open the "
                             "software again.")
        return 1
    except Exception:
        QMessageBox.critical(None, config.APP_NAME,
                             "The database could not be opened.\n\n" + traceback.format_exc())
        return 1

    _install_offline_message()
    settings = SettingsService(db)
    if settings.get(KEY_MODE) is None and settings.get(THEME_KEY) == "Classic Light":
        settings.set(KEY_MODE, "light")  # carry over the V2 light-theme choice
    theme().load(settings)
    apply_theme(app, None, asset_dir)

    from services import user_service
    if user_service.has_users(db):  # login is on once the first staff account exists
        from ui.login_dialog import LoginDialog
        if not LoginDialog(db).exec():
            return 0

    window = MainWindow(db)
    window.showMaximized()
    from PySide6.QtCore import QTimer
    QTimer.singleShot(500, window.show_welcome)  # first-run tour (skipped once seen)
    window.start_background_jobs()               # reminders + daily automatic backup
    return app.exec()


def _install_offline_message():
    """Shared online database: a save that fails because the internet is down
    shows a plain message instead of an error report."""
    from database.shared import SharedDatabaseError
    previous = sys.excepthook

    def hook(kind, exc, tb):
        if isinstance(exc, SharedDatabaseError):
            QMessageBox.warning(None, "Not Saved",
                                f"{exc}\n\nThis change was NOT saved. Please try again when the internet is back.")
            return
        previous(kind, exc, tb)

    sys.excepthook = hook


def _set_taskbar_identity():
    """Let Windows show our logo (not the Python logo) on the taskbar."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AdvantagePro.VPNAllocation.V3")
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
