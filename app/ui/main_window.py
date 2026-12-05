from PySide6.QtCore import QEvent, QSignalBlocker, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QButtonGroup, QMainWindow, QStackedWidget, QWidget

from app.config import APP_NAME, PAGE_SIZES, RESOURCES
from app.ui import theme
from app.ui.desktop import DesktopIntegration
from app.ui.pages.clients_page import ClientsPage
from app.ui.pages.settings_page import SettingsPage
from app.ui.protection import AutoLock
from app.ui.widgets.common import button, hbox, label, panel, state_icon, warning


class MainWindow(QMainWindow):
    def __init__(self, services):
        super().__init__()
        self.services = services
        self.desktop = None
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(RESOURCES / "app.ico")))
        self.setMinimumSize(1100, 700)
        self.resize(1600, 900)
        self.theme_state = None
        self.apply_appearance()
        body = QWidget()
        body.setObjectName("AppBody")
        main = hbox(0)
        body.setLayout(main)

        nav, navigation = panel("Sidebar", margins=(12, 20, 12, 14), spacing=4)
        nav.setFixedWidth(204)
        main.addWidget(nav)
        brand = hbox(10)
        brand.addSpacing(6)
        logo = label()
        logo.setPixmap(self.windowIcon().pixmap(28, 28))
        brand.addWidget(logo)
        brand.addWidget(label(APP_NAME, "brand"))
        brand.addStretch()
        navigation.addLayout(brand)
        navigation.addSpacing(34)
        navigation.addWidget(label("WORKSPACE", "sidebarCaption"))
        navigation.addSpacing(4)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        clients = button("Clients", "users-round", "nav", lambda: self.open_page(0))
        settings = button("Settings", "settings", "nav", lambda: self.open_page(1))
        for index, item in enumerate((clients, settings)):
            item.setCheckable(True)
            item.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            self.nav_group.addButton(item, index)
            navigation.addWidget(item)
        clients.setChecked(True)
        navigation.addStretch()
        local, local_layout = panel("SidebarInfo", margins=(12, 12, 12, 12), spacing=4)
        local_layout.addWidget(label("YOUR WORKSPACE", "sidebarCaption"))
        local_layout.addWidget(label("Client records & activity", "sidebarInfo"))
        navigation.addWidget(local)
        navigation.addSpacing(10)
        self.theme_toggle = button("Dark mode", kind="themeToggle", tooltip="Switch between light and dark themes")
        self.theme_toggle.setIcon(state_icon("moon", theme.LIGHT["sidebar_text"], "#C9BBFF"))
        self.theme_toggle.setIconSize(QSize(17, 17))
        self.theme_toggle.setCheckable(True)
        self.theme_toggle.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.theme_toggle.setChecked(self.theme_state[0])
        self.theme_toggle.toggled.connect(self.toggle_dark_mode)
        navigation.addWidget(self.theme_toggle)

        workspace, layout = panel("MainWorkspace", margins=(0, 0, 0, 0), spacing=0)
        self.stack = QStackedWidget()
        self.client_page = ClientsPage(services, self.default_page_size())
        self.settings_page = SettingsPage(services)
        self.stack.addWidget(self.client_page)
        self.stack.addWidget(self.settings_page)
        layout.addWidget(self.stack, 1)
        self.notice = label("", "notice")
        self.notice.setAccessibleName("Application status")
        self.notice.hide()
        layout.addWidget(self.notice)
        main.addWidget(workspace, 1)
        self.notice_timer = QTimer(self)
        self.notice_timer.setInterval(5500)
        self.notice_timer.setSingleShot(True)
        self.notice_timer.timeout.connect(self.notice.hide)
        self.client_page.settings_requested.connect(self.show_data_settings)
        self.client_page.notice.connect(self.show_notice)
        self.settings_page.notice.connect(self.show_notice)
        self.settings_page.catalog_changed.connect(self.reload_data)
        self.settings_page.data_changed.connect(self.reload_data)
        self.settings_page.appearance_changed.connect(self.apply_preferences)
        self.protection = AutoLock(self, body, services.protection)
        self.setCentralWidget(self.protection.pages)
        self.protection.lock()
        self.settings_page.protection_card.changed.connect(self.protection.reload)
        self.settings_page.desktop_settings_restored.connect(self.protection.reload)
        QApplication.instance().styleHints().colorSchemeChanged.connect(self.system_theme_changed)
        self.client_page.query.setFocus()

    def enable_desktop(self):
        self.desktop = DesktopIntegration(self, self.services.catalog)
        self.settings_page.desktop_card.setEnabled(self.desktop.hotkey.available)
        self.settings_page.hotkey_requested.connect(self.save_hotkey)
        self.settings_page.desktop_settings_restored.connect(self.desktop.refresh_shortcut)

    def save_hotkey(self, value):
        try:
            shortcut = self.desktop.save_shortcut(value)
        except (ValueError, OSError) as error:
            warning(self, error, "Show or Hide Shortcut")
            return
        self.settings_page.set_shortcut(shortcut)
        self.show_notice(f"Show or hide AccountPro with {shortcut}." if shortcut else "Global shortcut disabled.")

    def closeEvent(self, event):
        if self.desktop and self.desktop.has_tray() and not self.desktop.quitting:
            if self.protection.locked or not QApplication.instance().activeModalWidget():
                self.hide()
            event.ignore()
            return
        super().closeEvent(event)
        if event.isAccepted():
            self.protection.close()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.protection.show_gate)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.protection.focus_changed(Qt.ApplicationState.ApplicationInactive)
        if self.protection.gate is not None:
            self.protection.gate.hide()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and getattr(self, "desktop", None) and self.isMinimized():
            QTimer.singleShot(0, self.desktop.hide_minimized)

    def show_notice(self, message):
        self.notice.setText(message)
        self.notice.show()
        self.notice_timer.start()

    def open_page(self, page):
        if self.stack.currentIndex() != page:
            self.notice.hide()
            self.notice_timer.stop()
        self.stack.setCurrentIndex(page)
        self.nav_group.button(page).setChecked(True)
        if page == 1:
            self.settings_page.refresh()

    def show_data_settings(self):
        self.open_page(1)
        self.settings_page.show_data()

    def reload_data(self, message):
        self.client_page.refresh()
        self.show_notice(message)

    def default_page_size(self):
        value = int(self.services.catalog.setting("page_size", "10"))
        return value if value in PAGE_SIZES else 10

    def apply_preferences(self):
        self.apply_theme()
        self.client_page.profile.history.pager.set_size(self.default_page_size())

    def toggle_dark_mode(self, enabled):
        theme = "Dark" if enabled else "Light"
        self.services.catalog.save_settings({"theme": theme})
        self.settings_page.theme.setCurrentText(theme)
        self.apply_theme()

    def apply_theme(self):
        previous = self.theme_state
        self.apply_appearance()
        with QSignalBlocker(self.theme_toggle):
            self.theme_toggle.setChecked(self.theme_state[0])
        if self.theme_state == previous:
            return
        if self.client_page.current_id is not None:
            client = self.services.clients.get(self.client_page.current_id)
            if client is not None:
                self.client_page.profile.refresh_identity(client)
                self.client_page.profile.refresh_details(client)
        self.client_page.clients.viewport().update()
        self.client_page.profile.history.table.viewport().update()
        self.client_page.profile.files.table.viewport().update()
        self.settings_page.types.table.viewport().update()
        self.settings_page.statuses.table.viewport().update()

    def system_theme_changed(self):
        if self.services.catalog.setting("theme", "Light") == "System":
            self.apply_theme()

    def apply_appearance(self):
        app = QApplication.instance()
        setting = self.services.catalog.setting("theme", "Light")
        dark = setting == "Dark" or (setting == "System" and app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
        font_size = max(9, min(13, int(self.services.catalog.setting("font_size", "10"))))
        if self.theme_state == (dark, font_size):
            return
        self.theme_state = dark, font_size
        app.setProperty("darkMode", dark)
        app.setFont(QFont(theme.FONT_FAMILY, font_size))
        values = theme.tokens(dark)
        palette = QPalette()
        roles = {
            QPalette.ColorRole.Window: "canvas",
            QPalette.ColorRole.WindowText: "text",
            QPalette.ColorRole.Base: "surface",
            QPalette.ColorRole.AlternateBase: "row_alt",
            QPalette.ColorRole.Text: "text",
            QPalette.ColorRole.Button: "surface",
            QPalette.ColorRole.ButtonText: "text_secondary",
            QPalette.ColorRole.Highlight: "accent_subtle_hover",
            QPalette.ColorRole.HighlightedText: "text",
            QPalette.ColorRole.PlaceholderText: "text_muted",
            QPalette.ColorRole.ToolTipBase: "tooltip",
            QPalette.ColorRole.ToolTipText: "tooltip_text",
            QPalette.ColorRole.Link: "accent_text",
            QPalette.ColorRole.Mid: "border",
        }
        for role, token in roles.items():
            palette.setColor(role, QColor(values[token]))
        app.setPalette(palette)
        app.setStyleSheet(theme.stylesheet(dark))
