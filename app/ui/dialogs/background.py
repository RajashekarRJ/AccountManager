import logging

from PySide6.QtCore import QObject, QThread, Qt, Signal, Slot
from PySide6.QtWidgets import QDialog, QProgressBar, QVBoxLayout

from app.ui.widgets.common import label

logger = logging.getLogger(__name__)


class Worker(QObject):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, operation):
        super().__init__()
        self.operation = operation

    @Slot()
    def run(self):
        try:
            result = self.operation()
        except (ValueError, OSError) as error:
            self.failed.emit(str(error))
        except Exception:
            logger.exception("A background data operation failed.")
            self.failed.emit("AccountPro could not complete this operation. See the local logs for details.")
        else:
            self.succeeded.emit(result)


class BackgroundDialog(QDialog):
    def __init__(self, parent, title, operation):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.setMinimumWidth(380)
        self.result_value = None
        self.error = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 19, 20, 19)
        layout.addWidget(label(title, "section"))
        progress = QProgressBar()
        progress.setRange(0, 0)
        progress.setAccessibleName(title)
        layout.addWidget(progress)
        self.thread = QThread(self)
        self.worker = Worker(operation)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.thread.finished.connect(self.worker.deleteLater)
        self.worker.succeeded.connect(self.success)
        self.worker.failed.connect(self.failure)

    def reject(self):
        if not self.thread.isRunning():
            super().reject()

    def execute(self):
        self.thread.start()
        self.exec()
        return self.result_value, self.error

    @Slot(object)
    def success(self, result):
        self.result_value = result
        self.finish()

    @Slot(str)
    def failure(self, error):
        self.error = error
        self.finish()

    def finish(self):
        self.thread.quit()
        self.thread.wait()
        self.accept()
