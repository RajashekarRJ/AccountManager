from time import monotonic

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLineEdit, QStackedWidget, QVBoxLayout, QWidget
from shiboken6 import isValid

from app.services.protection import LOCK_DELAYS, matches_pin
from app.ui.dialogs.forms import FormDialog
from app.ui.widgets.common import button, heading, label, panel


def pin_field():
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    field.setInputMethodHints(Qt.InputMethodHint.ImhDigitsOnly | Qt.InputMethodHint.ImhHiddenText)
    field.setMaxLength(12)
    return field


class ProtectionDialog(FormDialog):
    def __init__(self, parent, service):
        super().__init__(parent, "Auto-lock", "Require a PIN after AccountPro has been out of focus.",
                         "Save Auto-lock", width=490, max_height=370)
        self.service = service
        token, minutes = service.preferences()
        self.enabled = self.add("Protection", QCheckBox("Enable auto-lock"))
        self.enabled.setChecked(True)
        self.delay = self.add("Lock after", QComboBox())
        for delay in LOCK_DELAYS:
            self.delay.addItem(f"{delay} {'minute' if delay == 1 else 'minutes'}", delay)
        self.delay.setCurrentIndex(self.delay.findData(minutes))
        self.current_pin = self.add("Current PIN", pin_field()) if token else None
        self.new_pin = self.add("New PIN", pin_field())
        self.new_pin.setPlaceholderText("Leave blank to keep the current PIN" if token else "6 to 12 digits")
        self.confirmation = self.add("Confirm new PIN", pin_field())
        self.enabled.toggled.connect(self.delay.setEnabled)
        self.enabled.toggled.connect(self.new_pin.setEnabled)
        self.enabled.toggled.connect(self.confirmation.setEnabled)

    def save(self):
        try:
            self.service.save(
                self.enabled.isChecked(), self.delay.currentData(),
                current_pin=self.current_pin.text() if self.current_pin else "",
                new_pin=self.new_pin.text(), confirmation=self.confirmation.text(),
            )
        except ValueError as error:
            self.invalid(error)
            return
        self.accept()


class ProtectionCard(QWidget):
    changed = Signal()

    def __init__(self, service):
        super().__init__()
        self.service = service
        card, layout = panel()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card)
        heading(layout, "Auto-lock", button("Configure Auto-lock", "settings", callback=self.configure))
        self.state = label("", "muted", True)
        layout.addWidget(self.state)
        self.refresh()

    def refresh(self):
        token, delay = self.service.preferences()
        unit = "minute" if delay == 1 else "minutes"
        self.state.setText(f"Locks after {delay} {unit} out of focus." if token else "Set a PIN to turn on auto-lock.")

    def configure(self):
        if ProtectionDialog(self, self.service).exec():
            self.refresh()
            self.changed.emit()


class UnlockDialog(FormDialog):
    def __init__(self, parent, controller):
        super().__init__(parent, "Unlock AccountPro", "Enter your AccountPro PIN to view client information.",
                         "Unlock", width=475, max_height=245)
        self.controller = controller
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.cancel_button.hide()
        self.pin = self.add("PIN", pin_field())
        self.pin.setFocus()

    def reject(self):
        pass

    def save(self):
        error = self.controller.check_pin(self.pin.text())
        if error:
            self.pin.clear()
            self.invalid(error)
            return
        self.accept()
        self.controller.unlock()


class AutoLock(QObject):
    def __init__(self, window, body, service):
        super().__init__(window)
        self.window = window
        self.service = service
        self.app = QApplication.instance()
        self.pages = QStackedWidget(window)
        self.pages.addWidget(body)
        cover = QWidget()
        layout = QVBoxLayout(cover)
        layout.addStretch()
        card, fields = panel(margins=(22, 20, 22, 20))
        card.setMaximumWidth(400)
        fields.addWidget(label("AccountPro is locked", "section"))
        fields.addWidget(button("Unlock", "shield-check", "primary", self.show_gate))
        layout.addWidget(card, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch()
        self.pages.addWidget(cover)
        self.hidden_dialogs = []
        self.gate = None
        self.locked = False
        self.closed = False
        self.lock_token = ""
        self.deadline = None
        self.failures = 0
        self.retry_at = 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.lock)
        self.app.installEventFilter(self)
        self.focus_connection = self.app.applicationStateChanged.connect(self.focus_changed)
        self.reload()

    def reload(self):
        self.token, minutes = self.service.preferences()
        self.delay_ms = minutes * 60_000
        self.timer.stop()
        self.deadline = None
        self.focus_changed(self.app.applicationState())

    def focus_changed(self, state):
        if self.closed:
            return
        has_focus = (state == Qt.ApplicationState.ApplicationActive
                     and self.window.isVisible() and not self.window.isMinimized())
        if has_focus:
            if self.deadline is not None and monotonic() >= self.deadline:
                self.lock()
            self.timer.stop()
            self.deadline = None
            if self.locked:
                QTimer.singleShot(0, self.show_gate)
        elif self.token and not self.locked and self.deadline is None:
            self.deadline = monotonic() + self.delay_ms / 1000
            self.timer.start(self.delay_ms)

    def belongs_to_window(self, widget):
        while widget is not None:
            if widget is self.window:
                return True
            widget = widget.parentWidget()
        return False

    def eventFilter(self, watched, event):
        if self.locked and event.type() == QEvent.Type.Show and isinstance(watched, QWidget):
            self.conceal(watched)
        return False

    def conceal(self, widget):
        if (widget.isWindow() and widget not in (self.window, self.gate) and self.belongs_to_window(widget)
                and not any(hidden is widget for hidden, _ in self.hidden_dialogs)):
            self.hidden_dialogs.append((widget, widget.windowOpacity()))
            widget.setWindowOpacity(0.0)

    def lock(self):
        if self.locked or not self.token:
            return
        self.locked = True
        self.lock_token = self.token
        self.timer.stop()
        self.deadline = None
        self.pages.setCurrentIndex(1)
        for widget in QApplication.topLevelWidgets():
            if widget.isVisible():
                self.conceal(widget)
        if self.app.applicationState() == Qt.ApplicationState.ApplicationActive:
            self.show_gate()

    def show_gate(self):
        if not self.locked or not self.window.isVisible() or self.window.isMinimized():
            return
        if self.gate is None:
            self.gate = UnlockDialog(self.window, self)
        self.gate.show()
        self.gate.raise_()
        self.gate.activateWindow()

    def check_pin(self, pin):
        if monotonic() < self.retry_at:
            return "Too many attempts. Wait 30 seconds before trying again."
        if matches_pin(pin, self.lock_token):
            return ""
        self.failures += 1
        if self.failures >= 5:
            self.retry_at = monotonic() + 30
            self.failures = 0
            return "Too many attempts. Wait 30 seconds before trying again."
        return "That PIN did not match."

    def unlock(self):
        self.locked = False
        self.lock_token = ""
        self.failures = 0
        self.retry_at = 0
        if self.gate is not None:
            self.gate.deleteLater()
            self.gate = None
        for widget, opacity in self.hidden_dialogs:
            if isValid(widget):
                widget.setWindowOpacity(opacity)
        self.hidden_dialogs.clear()
        self.pages.setCurrentIndex(0)
        self.reload()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        self.app.removeEventFilter(self)
        QObject.disconnect(self.focus_connection)
