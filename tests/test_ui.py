import ctypes
from ctypes import wintypes
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QDesktopServices, QImage
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QStyle,
    QStyleOptionComboBox, QSystemTrayIcon,
)

from app.ui.dialogs.catalog_dialog import CatalogDialog
from app.ui.dialogs.client_dialog import ClientDialog
from app.ui.dialogs.date_range import DateRangeDialog
from app.ui.dialogs.record_dialog import RecordDialog, ViewRecordDialog
from app.ui.dialogs.support_password import PasswordDialog, SupportPasswordActions
from app.ui.desktop import WM_HOTKEY, parse_hotkey
from app.ui.main_window import MainWindow
from app.ui.protection import ProtectionDialog
from app.ui.widgets.countries import country_code, flag_icon
from app.utils.validation import ValidationError
from main import create_application


@pytest.fixture(scope="session")
def qt_app():
    return QApplication.instance() or create_application([])


@pytest.fixture
def unshown_window(qt_app, services):
    widget = MainWindow(services)
    yield widget
    widget.close()
    qt_app.processEvents()


@pytest.fixture
def window(qt_app, unshown_window):
    unshown_window.show()
    qt_app.processEvents()
    return unshown_window


def visible_button(parent, text):
    return next(widget for widget in parent.findChildren(QPushButton) if widget.text() == text and widget.isVisible())


def click(widget):
    assert widget.isVisible() and widget.isEnabled()
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton)


def receive_dialog(expected, handler, trigger):
    errors = []

    def interact():
        dialog = QApplication.activeModalWidget()
        try:
            assert isinstance(dialog, expected)
            handler(dialog)
        except BaseException as error:
            errors.append(error)
            if dialog:
                dialog.reject()

    QTimer.singleShot(25, interact)
    trigger()
    if errors:
        raise errors[0]


def select_menu(label, trigger):
    errors = []

    def interact():
        menu = QApplication.activePopupWidget()
        try:
            assert isinstance(menu, QMenu)
            action = next(item for item in menu.actions() if item.text() == label)
            assert action.isEnabled()
            QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(action).center())
        except BaseException as error:
            errors.append(error)
            if menu:
                menu.close()

    QTimer.singleShot(8, interact)
    trigger()
    if errors:
        raise errors[0]


def confirm_changes(monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)


def test_startup_navigation_and_responsive_layout(unshown_window, services, qt_app):
    window = unshown_window
    assert window.size().width() == 1600 and window.size().height() == 900
    assert window.minimumWidth() == 1100 and window.minimumHeight() == 700
    window.show()
    qt_app.processEvents()
    assert window.stack.count() == 2 and window.stack.currentIndex() == 0
    assert window.client_page.workspace.currentWidget() is window.client_page.none
    assert services.database.paths.database.is_file()
    services.demo.load()
    window.client_page.refresh()
    page = window.client_page
    assert page.profile.tabs.count() == 3 and page.profile.history.model.rowCount() == 10
    for width, height in ((1600, 900), (1366, 768), (1100, 700)):
        window.resize(width, height)
        QTest.qWait(30)
        history = page.profile.history
        assert window.width() == width and window.height() == height
        assert history.table.viewport().height() >= 95
        assert page.profile.tabs.geometry().bottom() <= page.profile.height()
        if qt_app.platformName() == "windows":
            assert page.profile.metrics["last_activity"].text() == page.profile.metrics["last_activity"].full_text
            for combo in (history.types, history.statuses, page.country, page.scope):
                option = QStyleOptionComboBox()
                combo.initStyleOption(option)
                field = combo.style().subControlRect(
                    QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxEditField, combo,
                )
                assert combo.fontMetrics().horizontalAdvance(combo.currentText()) <= field.width()
        assert not history.types.geometry().intersects(history.statuses.geometry())
        assert history.query.geometry().right() < history.reload.geometry().left()
    click(visible_button(window, "Settings"))
    assert window.stack.currentIndex() == 1 and window.settings_page.tabs.count() == 4
    click(visible_button(window, "Clients"))
    assert window.stack.currentIndex() == 0


def test_empty_directory_keeps_controls_compact(window, services, qt_app):
    page = window.client_page
    for dark in (False, True):
        window.theme_toggle.setChecked(dark)
        for width, height in ((1100, 700), (1600, 1000)):
            window.resize(width, height)
            qt_app.processEvents()
            empty_search_y = page.query.y()
            assert empty_search_y < 150
            assert page.pager.height() < 60
            assert page.list_caption.height() < 40
            assert page.list_area.height() > 200
            services.demo.load()
            page.refresh()
            qt_app.processEvents()
            assert abs(page.query.y() - empty_search_y) <= 2
            page.query.setText("no matching client 987654")
            page.filter_changed()
            qt_app.processEvents()
            assert abs(page.query.y() - empty_search_y) <= 2
            assert page.pager.height() < 60
            assert page.list_empty.isVisible()
            page.query.clear()
            services.demo.remove()
            page.refresh()


def test_client_buttons_duplicate_notice_search_archive_restore_delete(window, services, monkeypatch):
    page = window.client_page

    def new_client(dialog):
        click(dialog.save_button)
        assert "required" in dialog.error.text()
        dialog.inputs["full_name"].setText("Sam Fiction")
        dialog.inputs["country"].setText("Canada")
        dialog.inputs["email"].setText("sam@example.com")
        click(dialog.save_button)

    receive_dialog(ClientDialog, new_client, lambda: click(visible_button(page, "Add Client")))
    client_id = page.current_id
    assert services.clients.get(client_id)["full_name"] == "Sam Fiction"

    def edit_client(dialog):
        dialog.inputs["location"].setText("Halifax")
        click(dialog.save_button)

    receive_dialog(ClientDialog, edit_client, lambda: click(visible_button(page, "Edit Client")))
    assert services.clients.get(client_id)["location"] == "Halifax"
    search_refresh = QSignalSpy(page.debounce.timeout)
    page.query.setText("Halifax")
    assert search_refresh.wait(2000)
    assert page.clients.count() == 1
    page.country.setCurrentIndex(page.country.findText("Canada"))
    assert page.clients.count() == 1
    confirm_changes(monkeypatch)
    page.profile.client_menu.actions()[0].trigger()
    assert page.scope.currentText() == "Archived" and services.clients.get(client_id)["archived_at"]
    page.profile.client_menu.actions()[0].trigger()
    assert page.scope.currentText() == "Current" and not services.clients.get(client_id)["archived_at"]
    page.profile.client_menu.actions()[-1].trigger()
    assert services.clients.search()[1] == 0 and page.workspace.currentWidget() is page.none


def test_click_work_history_actions_and_date_filter(window, services, client, pdf, monkeypatch):
    page = window.client_page
    page.refresh()
    history = page.profile.history
    captured = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: captured.append(url) or True)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(pdf), "PDF files (*.pdf)"))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: ([str(pdf)], "PDF files (*.pdf)"))

    def fill_record(dialog):
        assert "Score" not in {field.text() for field in dialog.findChildren(QLabel)}
        assert dialog.attempt.text() == "1"
        dialog.types.setCurrentIndex(dialog.types.findText("DA"))
        dialog.title.setText("Spreadsheet screening")
        dialog.status.setCurrentIndex(dialog.status.findText("Passed"))
        dialog.notes.setPlainText("Recorded by the client")
        dialog.linkedin.setText("https://www.linkedin.com/in/accountpro-demo-test")
        click(visible_button(dialog.pdf, "Choose PDF"))
        click(visible_button(dialog.extra, "Choose PDF"))
        click(dialog.save_button)

    receive_dialog(RecordDialog, fill_record, lambda: click(history.add))
    assert page.profile.metrics["total"].text() == "1"
    record = history.model.rows[0]
    assert len(services.attachments.list(client, record["id"])) == 2
    assert "Score" not in history.model.headers
    type_index = history.model.index(0, history.model.headers.index("Test Type"))
    assert type_index.data() is None
    assert type_index.data(Qt.ItemDataRole.ToolTipRole) == "DA"
    assert not type_index.data(Qt.ItemDataRole.DecorationRole).pixmap(24, 24).isNull()
    title_column = history.model.headers.index("Title")
    assert history.table.horizontalHeader().visualIndex(title_column) == 2
    assert history.model.index(0, title_column).data() == "Spreadsheet screening"

    def click_cell(heading):
        index = history.model.index(0, history.model.headers.index(heading))
        history.table.scrollTo(index)
        QTest.mouseClick(history.table.viewport(), Qt.MouseButton.LeftButton, pos=history.table.visualRect(index).center())

    click_cell("PDF")
    click_cell("LinkedIn URL")
    assert captured[0].isLocalFile() and Path(captured[0].toLocalFile()).is_file()
    assert captured[1].host() == "www.linkedin.com"
    def view_record(dialog):
        captions = {field.text() for field in dialog.findChildren(QLabel)}
        assert "Spreadsheet screening" in captions and "Score" not in captions
        click(visible_button(dialog, "Close"))

    receive_dialog(ViewRecordDialog, view_record,
                   lambda: select_menu("View record", lambda: click_cell("Actions")))

    def edit_record(dialog):
        assert "Score" not in {field.text() for field in dialog.findChildren(QLabel)}
        assert dialog.title.text() == "Spreadsheet screening"
        dialog.title.setText("Reporting exercise")
        dialog.notes.setPlainText("Corrected")
        click(dialog.save_button)

    receive_dialog(RecordDialog, edit_record, lambda: select_menu("Edit record", lambda: click_cell("Actions")))
    assert services.history.get(record["id"])["notes"] == "Corrected"
    search_refresh = QSignalSpy(history.model.modelReset)
    history.query.setText("REPORTING")
    assert search_refresh.wait(2000)
    assert history.model.rowCount() == 1 and history.model.index(0, title_column).data() == "Reporting exercise"
    history.query.setText("not found")
    assert search_refresh.wait(2000)
    assert history.model.rowCount() == 0
    history.query.clear()
    assert search_refresh.wait(2000)
    assert history.model.rowCount() == 1

    def filter_date(dialog):
        toggle, picker = dialog.fields[0]
        toggle.setChecked(True)
        picker.setDate(picker.date().addDays(1))
        click(dialog.save_button)

    receive_dialog(DateRangeDialog, filter_date, lambda: click(history.dates))
    assert history.model.rowCount() == 0

    def clear_date(dialog):
        dialog.fields[0][0].setChecked(False)
        click(dialog.save_button)

    receive_dialog(DateRangeDialog, clear_date, lambda: click(history.dates))
    click(history.reload)
    assert history.model.rowCount() == 1
    confirm_changes(monkeypatch)
    select_menu("Delete record", lambda: click_cell("Actions"))
    assert history.model.rowCount() == 0 and page.profile.metrics["total"].text() == "0"


def test_client_files_toolbar(window, services, client, pdf, monkeypatch):
    window.client_page.refresh()
    profile = window.client_page.profile
    profile.tabs.setCurrentIndex(2)
    files = profile.files
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(pdf), "PDF files (*.pdf)"))
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("New name", True))
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url) or True)
    confirm_changes(monkeypatch)
    click(visible_button(files, "Upload PDF"))
    click(visible_button(files, "Upload Resume"))
    assert files.model.rowCount() == 2
    files.table.selectRow(0)
    click(files.open_button)
    assert len(opened) == 1 and opened[0].isLocalFile()
    click(files.rename_button)
    assert files.model.rows[0]["filename"] == "New name.pdf"
    files.table.selectRow(0)
    click(files.remove_button)
    assert files.model.rowCount() == 1 and services.attachments.list(client)[0]["document_category"] == "Document"


def test_settings_catalogs_and_appearance(window, services, client, monkeypatch, tmp_path):
    click(visible_button(window, "Settings"))
    settings = window.settings_page
    source = tmp_path / "custom-icon.png"
    image = QImage(32, 32, QImage.Format.Format_RGB32)
    image.fill(QColor("#267322"))
    assert image.save(str(source))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), "Icons"))

    def add_type(dialog):
        dialog.name.setText("New test type")
        dialog.color.setText("#006688")
        dialog.order.setValue(1)
        click(visible_button(dialog, "Choose Icon"))
        click(dialog.save_button)

    receive_dialog(CatalogDialog, add_type, lambda: click(visible_button(settings.types, "Add Test Type")))
    assert settings.types.model.rows[0]["name"] == "New test type"
    assert settings.types.model.rows[0]["icon_png"].startswith(b"\x89PNG")
    settings.tabs.setCurrentIndex(1)

    def add_status(dialog):
        dialog.name.setText("Reviewed")
        dialog.category.setCurrentText("Completed")
        click(dialog.save_button)

    receive_dialog(CatalogDialog, add_status, lambda: click(visible_button(settings.statuses, "Add Status")))
    assert any(row["name"] == "Reviewed" for row in services.catalog.list("status", active=True))
    settings.tabs.setCurrentIndex(3)
    settings.theme.setCurrentText("Dark")
    settings.font.setValue(13)
    settings.page_size.setCurrentText("25")
    click(visible_button(settings, "Save Preferences"))
    assert QApplication.instance().property("darkMode")
    assert window.theme_toggle.isChecked()
    assert services.catalog.setting("font_size", "") == "13"
    assert window.client_page.profile.history.pager.size == 25
    click(visible_button(window, "Clients"))
    window.resize(1100, 700)
    QTest.qWait(25)
    assert window.width() == 1100 and window.client_page.profile.history.table.viewport().height() > 75
    history = window.client_page.profile.history

    def check_new_options(dialog):
        assert dialog.types.findText("New test type") >= 0 and dialog.status.findText("Reviewed") >= 0
        assert not dialog.types.itemIcon(dialog.types.findText("New test type")).isNull()
        click(visible_button(dialog, "Cancel"))

    receive_dialog(RecordDialog, check_new_options, lambda: click(history.add))


def test_sidebar_dark_mode_syncs_and_persists_without_resetting_history(window, services, qt_app):
    services.demo.load()
    window.client_page.refresh()
    history = window.client_page.profile.history
    history.pager.set_size(25)
    click(history.pager.next)
    current_client = window.client_page.current_id
    toggle = visible_button(window, "Dark mode")

    click(toggle)
    assert qt_app.property("darkMode") and toggle.isChecked()
    assert services.catalog.setting("theme", "") == "Dark"
    assert window.client_page.current_id == current_client
    assert history.pager.page == 1 and history.pager.size == 25

    click(visible_button(window, "Settings"))
    settings = window.settings_page
    settings.tabs.setCurrentIndex(3)
    assert settings.theme.currentText() == "Dark"
    settings.font.setValue(12)
    QTest.keyClick(toggle, Qt.Key.Key_Space)
    assert not qt_app.property("darkMode") and not toggle.isChecked()
    assert settings.theme.currentText() == "Light" and settings.font.value() == 12
    assert services.catalog.setting("theme", "") == "Light"

    toggle.setChecked(True)
    reopened = MainWindow(services)
    try:
        assert reopened.theme_toggle.isChecked() and qt_app.property("darkMode")
    finally:
        reopened.close()


def test_auto_lock_covers_workspace_and_resumes_open_dialog(window, services):
    click(visible_button(window, "Settings"))
    settings = window.settings_page
    settings.tabs.setCurrentIndex(3)

    def configure(dialog):
        dialog.delay.setCurrentIndex(dialog.delay.findData(2))
        dialog.new_pin.setText("813624")
        dialog.confirmation.setText("813624")
        click(dialog.save_button)

    receive_dialog(ProtectionDialog, configure, lambda: click(visible_button(settings, "Configure Auto-lock")))
    token, minutes = services.protection.preferences()
    assert minutes == 2 and token and "813624" not in token
    protection = window.protection
    assert protection.delay_ms == 120_000
    protection.delay_ms = 45
    protection.focus_changed(Qt.ApplicationState.ApplicationInactive)
    protection.focus_changed(Qt.ApplicationState.ApplicationActive)
    QTest.qWait(80)
    assert not protection.locked

    pending = QDialog(window)
    pending.setModal(True)
    draft = QLineEdit("Unsaved notes", pending)
    pending.show()
    QTest.qWait(25)
    protection.focus_changed(Qt.ApplicationState.ApplicationInactive)
    QTest.qWait(100)
    assert protection.locked and protection.pages.currentIndex() == 1
    assert pending.windowOpacity() == 0.0
    protection.focus_changed(Qt.ApplicationState.ApplicationActive)
    QTest.qWait(30)
    unlock = protection.gate
    assert unlock.isVisible()
    unlock.pin.setText("111111")
    click(unlock.save_button)
    assert protection.locked and "did not match" in unlock.error.text()
    unlock.pin.setText("813624")
    click(unlock.save_button)
    assert not protection.locked and protection.pages.currentIndex() == 0
    assert pending.isVisible() and pending.windowOpacity() == 1.0 and draft.text() == "Unsaved notes"
    pending.close()

    protection.delay_ms = 45
    protection.focus_changed(Qt.ApplicationState.ApplicationActive)
    window.hide()
    QTest.qWait(100)
    assert protection.locked
    window.show()
    QTest.qWait(30)
    unlock = protection.gate
    assert unlock.isVisible()
    unlock.pin.setText("813624")
    click(unlock.save_button)
    assert not protection.locked

    reopened = MainWindow(services)
    try:
        assert reopened.protection.locked and reopened.protection.pages.currentIndex() == 1
    finally:
        reopened.close()


def test_settings_data_management_buttons_use_workers(window, services, tmp_path, monkeypatch):
    window.show_data_settings()
    settings = window.settings_page
    source = tmp_path / "source.csv"
    source.write_text("full_name,country\nSam Fiction,Japan\n", encoding="utf-8")
    destination = tmp_path / "export.csv"
    backup = tmp_path / "backup.zip"
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), "CSV files (*.csv)"))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(destination), "CSV files (*.csv)"))
    click(visible_button(settings, "Import Clients from CSV"))
    assert services.clients.search()[1] == 1
    click(visible_button(settings, "Export Clients to CSV"))
    assert "Sam Fiction" in destination.read_text(encoding="utf-8-sig")
    click(visible_button(settings, "Export Work History to CSV"))
    assert "attempt_number" in destination.read_text(encoding="utf-8-sig")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(backup), "AccountPro backup (*.zip)"))
    click(visible_button(settings, "Create Backup"))
    assert backup.is_file()
    click(settings.load_demo)
    assert services.demo.exists() and not settings.load_demo.isEnabled()
    confirm_changes(monkeypatch)
    click(settings.remove_demo)
    assert not services.demo.exists()
    services.clients.delete(services.clients.search()[0][0]["id"])
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(backup), "AccountPro backup (*.zip)"))
    click(visible_button(settings, "Restore Backup"))
    assert services.clients.search()[1] == 1
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url) or True)
    click(visible_button(settings, "Open Local Data Folder"))
    assert Path(opened[0].toLocalFile()) == services.database.paths.root


def test_page_sizing_filters_and_sort_header(window, services):
    services.demo.load()
    window.client_page.refresh()
    history = window.client_page.profile.history
    assert history.pager.pages == 4
    click(history.pager.next)
    assert history.pager.page == 1 and history.model.offset == 10
    click(history.pager.previous)
    assert history.pager.page == 0
    history.pager.set_size(25)
    assert history.model.rowCount() == 25
    history.types.setCurrentIndex(history.types.findText("DA"))
    assert all(row["test_type"] == "DA" for row in history.model.rows)
    history.statuses.setCurrentIndex(history.statuses.findText("Passed"))
    assert all(row["status"] == "Passed" for row in history.model.rows)
    indicator = history.table.horizontalHeader()
    indicator.sectionClicked.emit(2)
    numbers = [row["attempt_number"] for row in history.model.rows]
    assert numbers == sorted(numbers) and len(numbers) > 1


def test_avatar_flags_and_google_remote_reference(window, services, client, tmp_path, monkeypatch):
    window.client_page.refresh()
    profile = window.client_page.profile
    image = QImage(250, 200, QImage.Format.Format_RGB32)
    image.fill(QColor("#6832BB"))
    source = tmp_path / "avatar.png"
    assert image.save(str(source))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), "Images"))

    def add_avatar(dialog):
        dialog.inputs["country"].setText("United Kingdom")
        dialog.inputs["google_remote"].setText("Studio test workstation")
        click(visible_button(dialog, "Choose Image"))
        assert dialog.avatar_editor.photo
        click(dialog.save_button)

    receive_dialog(ClientDialog, add_avatar, lambda: click(visible_button(profile, "Edit Client")))
    saved_client = services.clients.get(client)
    assert saved_client["google_remote"] == "Studio test workstation"
    assert saved_client["avatar_png"].startswith(b"\x89PNG")
    assert profile.country_flag.toolTip() == "United Kingdom" and not profile.country_flag.pixmap().isNull()
    assert not profile.avatar_layout.itemAt(0).widget().pixmap().isNull()
    source.unlink()
    assert country_code("UK") == "gb" and country_code("Côte d’Ivoire") == "ci"
    assert country_code("日本") == "jp" and country_code("Scotland") == "gb-sct"
    assert country_code("Unrecognized country") == "xx" and not flag_icon("xx").pixmap(16, 12).isNull()
    backup = services.backups.create(tmp_path / "avatar-backup.zip")

    def remove_avatar(dialog):
        click(dialog.avatar_editor.remove_button)
        click(dialog.save_button)

    receive_dialog(ClientDialog, remove_avatar, lambda: click(visible_button(profile, "Edit Client")))
    assert services.clients.get(client)["avatar_png"] is None
    services.backups.restore(backup)
    assert services.clients.get(client)["avatar_png"] == saved_client["avatar_png"]


def test_password_controls_mask_and_remove_password(window, services, client, monkeypatch):
    if not services.clients.credentials.available:
        pytest.skip("Windows Credential Manager is required.")
    window.client_page.refresh()
    profile = window.client_page.profile
    profile.tabs.setCurrentIndex(1)
    controls = profile.details.findChild(SupportPasswordActions)
    secret = "Synthetic test PIN"

    def save_password(dialog):
        dialog.password.setText(secret)
        assert dialog.password.displayText() != secret
        click(dialog.save_button)

    def view_password(dialog):
        assert dialog.password.displayText() != secret
        click(dialog.reveal)
        assert dialog.password.displayText() == secret
        click(dialog.reveal)
        click(visible_button(dialog, "Close"))

    try:
        receive_dialog(PasswordDialog, save_password, lambda: click(controls.edit_button))
        assert controls.view_button.isEnabled()
        receive_dialog(PasswordDialog, view_password, lambda: click(controls.view_button))
        confirm_changes(monkeypatch)
        click(controls.remove_button)
        assert not controls.view_button.isEnabled()
    finally:
        services.clients.remove_support_password(client)


def test_hotkey_validation_and_tray_lifecycle(window, services, qt_app, monkeypatch):
    assert parse_hotkey("Ctrl+Alt+F10")[2] == 0x79 and parse_hotkey("") is None
    for invalid in ("F10", "Ctrl+F12", "Ctrl+Alt+X, Ctrl+Alt+Z"):
        with pytest.raises(ValidationError):
            parse_hotkey(invalid)
    if qt_app.platformName() != "windows" or not QSystemTrayIcon.isSystemTrayAvailable():
        pytest.skip("The Windows notification area is required.")
    services.catalog.save_settings({"hotkey": ""})
    quit_on_close = qt_app.quitOnLastWindowClosed()
    window.enable_desktop()
    desktop = window.desktop
    try:
        assert desktop.has_tray()
        window.close()
        assert not window.isVisible()
        desktop.tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
        assert window.isVisible()
        window.showMinimized()
        QTest.qWait(30)
        assert not window.isVisible()
        desktop.window_action.trigger()
        assert window.isVisible() and not window.isMinimized()

        click(visible_button(window, "Settings"))
        settings = window.settings_page
        settings.tabs.setCurrentIndex(3)
        settings.set_shortcut("Ctrl+Alt+F23")
        click(visible_button(settings, "Save Shortcut"))
        assert desktop.hotkey.shortcut == services.catalog.setting("hotkey", "") == "Ctrl+Alt+F23"
        post = ctypes.WinDLL("User32", use_last_error=True).PostMessageW
        post.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        post.restype = wintypes.BOOL
        assert post(desktop.hotkey.handle, WM_HOTKEY, desktop.hotkey.active_id, 0)
        QTest.qWait(50)
        assert not window.isVisible()
        assert post(desktop.hotkey.handle, WM_HOTKEY, desktop.hotkey.active_id, 0)
        QTest.qWait(50)
        assert window.isVisible()
        click(visible_button(settings.desktop_card, "Clear"))
        click(visible_button(settings, "Save Shortcut"))
        assert desktop.hotkey.active_id is None and services.catalog.setting("hotkey", "missing") == ""
        exited = []
        monkeypatch.setattr(qt_app, "quit", lambda: exited.append(True))
        desktop.tray.contextMenu().actions()[-1].trigger()
        assert desktop.quitting and exited
    finally:
        qt_app.aboutToQuit.disconnect(desktop.close)
        desktop.close()
        window.desktop = None
        qt_app.setQuitOnLastWindowClosed(quit_on_close)
