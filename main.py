import logging
from logging.handlers import RotatingFileHandler
import sys

from PySide6.QtCore import QLockFile
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from app.config import APP_NAME, RESOURCES, Paths
from app.services.context import Services
from app.ui.main_window import MainWindow


def create_application(args=None):
    app = QApplication(args if args is not None else sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setWindowIcon(QIcon(str(RESOURCES / "app.ico")))
    return app


def configure_logs(paths):
    handler = RotatingFileHandler(paths.root / "logs" / "accountpro.log",
                                  maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    logging.basicConfig(handlers=[handler], level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")

    def handle_error(exc_type, value, traceback):
        logging.error("Unhandled error", exc_info=(exc_type, value, traceback))
        QMessageBox.critical(None, APP_NAME, "AccountPro encountered a problem. See the local logs for details.")

    sys.excepthook = handle_error


def main():
    app = create_application()
    paths = Paths.local()
    try:
        (paths.root / "config").mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(paths.root / "config" / "instance.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            QMessageBox.information(None, APP_NAME, "AccountPro is already open or this data folder cannot be locked. "
                                    "If the app is running, look for its icon in the Windows notification area.")
            return 1
        (paths.root / "logs").mkdir(parents=True, exist_ok=True)
        configure_logs(paths)
        services = Services(paths)
        window = MainWindow(services)
        window.enable_desktop()
    except Exception as error:
        logging.exception("AccountPro could not start.")
        QMessageBox.critical(None, APP_NAME, f"AccountPro could not start.\n\n{error}")
        return 1
    logging.info("AccountPro started.")
    window.show()
    result = app.exec()
    lock.unlock()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
