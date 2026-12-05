import ctypes
from ctypes import wintypes
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from app.config import APP_NAME, DEFAULT_HOTKEY
from app.ui.widgets.common import icon
from app.utils.validation import ValidationError

WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000
MODIFIERS = {
    Qt.KeyboardModifier.AltModifier: 0x0001,
    Qt.KeyboardModifier.ControlModifier: 0x0002,
    Qt.KeyboardModifier.ShiftModifier: 0x0004,
    Qt.KeyboardModifier.MetaModifier: 0x0008,
}


def parse_hotkey(value):
    if not value:
        return None
    sequence = QKeySequence.fromString(value, QKeySequence.SequenceFormat.PortableText)
    if sequence.count() != 1 or Qt.Key.Key_unknown == sequence[0].key():
        raise ValidationError("Enter one keyboard shortcut.")
    combo = sequence[0]
    keys = combo.keyboardModifiers()
    if not keys & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier):
        raise ValidationError("Include Ctrl, Alt, or the Windows key in the shortcut.")
    modifiers = MOD_NOREPEAT
    for qt_modifier, windows_modifier in MODIFIERS.items():
        if keys & qt_modifier:
            modifiers |= windows_modifier
    key = combo.key()
    if Qt.Key.Key_0 <= key <= Qt.Key.Key_9 or Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
        virtual_key = int(key)
    elif Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24 and key != Qt.Key.Key_F12:
        virtual_key = 0x70 + int(key - Qt.Key.Key_F1)
    else:
        raise ValidationError("Use a letter, digit, or function key other than F12.")
    return sequence.toString(QKeySequence.SequenceFormat.PortableText), modifiers, virtual_key


class WindowsHotkey(QAbstractNativeEventFilter):
    available = sys.platform == "win32"

    def __init__(self, app, window, callback):
        super().__init__()
        self.app = app
        self.callback = callback
        self.active_id = None
        self.shortcut = ""
        if not self.available:
            return
        self.handle = int(window.winId())
        dll = ctypes.WinDLL("User32", use_last_error=True)
        self.register = dll.RegisterHotKey
        self.register.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
        self.register.restype = wintypes.BOOL
        self.unregister = dll.UnregisterHotKey
        self.unregister.argtypes = (wintypes.HWND, ctypes.c_int)
        self.unregister.restype = wintypes.BOOL
        app.installNativeEventFilter(self)

    def configure(self, value):
        if not self.available:
            raise ValidationError("Global shortcuts require Windows.")
        parsed = parse_hotkey(value)
        if parsed is None:
            self.clear()
            return ""
        shortcut, modifiers, key = parsed
        if shortcut == self.shortcut:
            return shortcut
        next_id = 0x3510 if self.active_id != 0x3510 else 0x3511
        if not self.register(self.handle, next_id, modifiers, key):
            raise ValidationError("Windows could not register this shortcut. Try a different key combination.")
        self.clear()
        self.active_id = next_id
        self.shortcut = shortcut
        return shortcut

    def clear(self):
        if self.active_id is not None:
            self.unregister(self.handle, self.active_id)
        self.active_id = None
        self.shortcut = ""

    def close(self):
        self.clear()
        if self.available:
            self.app.removeNativeEventFilter(self)

    def nativeEventFilter(self, event_type, message):
        if self.active_id is not None and bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            event = wintypes.MSG.from_address(int(message))
            if event.message == WM_HOTKEY and event.hWnd == self.handle and event.wParam == self.active_id:
                QTimer.singleShot(0, self.callback)
                return True, 0
        return False, 0


class DesktopIntegration(QObject):
    def __init__(self, window, catalog):
        super().__init__(window)
        self.window = window
        self.catalog = catalog
        self.app = QApplication.instance()
        self.hotkey = WindowsHotkey(self.app, window, self.toggle_window)
        self.tray = QSystemTrayIcon(icon("tray"), self)
        self.quitting = False
        if QSystemTrayIcon.isSystemTrayAvailable():
            menu = QMenu(window)
            self.window_action = menu.addAction("Hide AccountPro", self.toggle_window)
            menu.addSeparator()
            menu.addAction("Quit AccountPro", self.quit)
            menu.aboutToShow.connect(self.update_menu)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(self.tray_clicked)
            self.tray.show()
            self.app.setQuitOnLastWindowClosed(False)
        self.refresh_shortcut()
        self.app.aboutToQuit.connect(self.close)

    def has_tray(self):
        return self.tray.isVisible()

    def update_menu(self):
        hidden = not self.window.isVisible() or self.window.isMinimized()
        self.window_action.setText("Show AccountPro" if hidden else "Hide AccountPro")

    def tray_clicked(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_window()

    def toggle_window(self):
        if self.quitting or (self.app.activeModalWidget() and not self.window.protection.locked):
            return
        if self.window.isVisible() and not self.window.isMinimized():
            self.window.hide()
        else:
            self.window.setWindowState(self.window.windowState() & ~Qt.WindowState.WindowMinimized)
            self.window.show()
            self.window.raise_()
            self.window.activateWindow()

    def hide_minimized(self):
        if (self.has_tray() and self.window.isMinimized()
                and (self.window.protection.locked or not self.app.activeModalWidget())):
            self.window.hide()

    def refresh_shortcut(self):
        if self.hotkey.available:
            try:
                self.hotkey.configure(self.catalog.setting("hotkey", DEFAULT_HOTKEY))
            except ValidationError as error:
                self.window.show_notice(str(error))
        self.update_tooltip()

    def save_shortcut(self, value):
        shortcut = self.hotkey.configure(value)
        self.catalog.save_settings({"hotkey": shortcut})
        self.update_tooltip()
        return shortcut

    def update_tooltip(self):
        shortcut = self.hotkey.shortcut
        self.tray.setToolTip(f"{APP_NAME} ({shortcut})" if shortcut else APP_NAME)

    def quit(self):
        if self.app.activeModalWidget():
            return
        self.quitting = True
        self.app.quit()

    def close(self):
        self.hotkey.close()
        self.tray.hide()
