from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFormLayout, QGridLayout, QKeySequenceEdit, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from app.config import DEFAULT_HOTKEY, PAGE_SIZES
from app.ui.dialogs.background import BackgroundDialog
from app.ui.protection import ProtectionCard
from app.ui.widgets.catalog_panel import CatalogPanel
from app.ui.widgets.common import (
    ask, button, file_size, hbox, icon, label, open_file, panel, scroll_area, warning,
)


class SettingsPage(QWidget):
    data_changed = Signal(str)
    appearance_changed = Signal()
    catalog_changed = Signal(str)
    notice = Signal(str)
    hotkey_requested = Signal(str)
    desktop_settings_restored = Signal()

    def __init__(self, services):
        super().__init__()
        self.services = services
        self.paths = services.database.paths
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(16)
        header = QVBoxLayout()
        header.setSpacing(3)
        header.addWidget(label("Settings", "pageTitle"))
        header.addWidget(label("Manage test options, local data, and application preferences.", "muted"))
        layout.addLayout(header)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.types = CatalogPanel(services.catalog, "type")
        self.statuses = CatalogPanel(services.catalog, "status")
        self.types.changed.connect(self.catalog_changed.emit)
        self.statuses.changed.connect(self.catalog_changed.emit)
        for widget, glyph, title in (
            (self.types, "clipboard-list", "Test Types"), (self.statuses, "badge-check", "Status Options"),
            (self.data_page(), "database", "Data Management"), (self.appearance_page(), "palette", "Appearance"),
        ):
            self.tabs.addTab(widget, icon(glyph), title)
        self.refresh()

    def data_page(self):
        area, layout = panel("Plain", margins=(16, 16, 16, 16))
        layout.addWidget(label("Data Management", "section"))
        grid = QGridLayout()
        grid.setSpacing(11)
        layout.addLayout(grid)
        csv_card, csv_layout = panel(spacing=8)
        csv_layout.addWidget(label("CSV Import and Export", "section"))
        csv_layout.addWidget(label("Import client profiles or export client and work history records.", "muted", True))
        for title, glyph, fn in (
            ("Import Clients from CSV", "upload", self.import_clients),
            ("Export Clients to CSV", "download", lambda: self.export_csv("clients")),
            ("Export Work History to CSV", "download", lambda: self.export_csv("work_history")),
        ):
            csv_layout.addWidget(button(title, glyph, "row", fn))
        grid.addWidget(csv_card, 0, 0)
        backup_card, backup_layout = panel(spacing=8)
        backup_layout.addWidget(label("Backups", "section"))
        backup_layout.addWidget(label("A backup contains the SQLite database and every managed PDF.", "muted", True))
        backup_layout.addWidget(button("Create Backup", "cloud-download", "row", self.create_backup))
        backup_layout.addWidget(button("Restore Backup", "rotate-ccw", "row", self.restore_backup))
        backup_layout.addStretch()
        grid.addWidget(backup_card, 0, 1)
        storage, storage_layout = panel(spacing=8)
        storage_layout.addWidget(label("Local Storage", "section"))
        storage_layout.addWidget(label("Database location", "micro"))
        loc = label(str(self.paths.database), wrap=True)
        loc.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        storage_layout.addWidget(loc)
        self.db_size = label("", "muted")
        storage_layout.addWidget(self.db_size)
        storage_layout.addWidget(button("Open Local Data Folder", "folder-open", "row",
                                        lambda: open_file(self, self.paths.root)))
        grid.addWidget(storage, 1, 0)
        demo, demo_layout = panel(spacing=8)
        demo_layout.addWidget(label("Demo Data", "section"))
        demo_layout.addWidget(label("Explore AccountPro with fictional client profiles, test records, and sample PDFs.", "muted", True))
        self.load_demo = button("Load Demo Data", "database", "row", self.load_demo_data)
        self.remove_demo = button("Remove Demo Data", "trash-2", "row", self.remove_demo_data)
        demo_layout.addWidget(self.load_demo)
        demo_layout.addWidget(self.remove_demo)
        demo_layout.addStretch()
        grid.addWidget(demo, 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addStretch()
        return scroll_area(area)

    def appearance_page(self):
        area, layout = panel("Plain", margins=(16, 16, 16, 16))
        layout.addWidget(label("Appearance", "section"))
        card, content = panel()
        form = QFormLayout()
        form.setVerticalSpacing(12)
        self.theme = QComboBox()
        self.theme.setAccessibleName("Theme")
        self.theme.addItems(["Light", "Dark", "System"])
        form.addRow("Theme", self.theme)
        self.font = QSpinBox()
        self.font.setAccessibleName("Font size")
        self.font.setRange(9, 13)
        self.font.setSuffix(" pt")
        form.addRow("Font size", self.font)
        self.page_size = QComboBox()
        self.page_size.setAccessibleName("Default records per page")
        self.page_size.addItems([str(size) for size in PAGE_SIZES])
        form.addRow("Default records per page", self.page_size)
        content.addLayout(form)
        actions = hbox()
        actions.addStretch()
        actions.addWidget(button("Save Preferences", "check", "primary", self.save_appearance))
        content.addLayout(actions)
        layout.addWidget(card)
        desktop, shortcut_layout = panel()
        shortcut_layout.addWidget(label("Windows Tray and Shortcut", "section"))
        shortcut_layout.addWidget(label(
            "Show or hide AccountPro from anywhere. Clear the field to disable the shortcut.", "muted", True,
        ))
        shortcut_row = hbox()
        self.shortcut = QKeySequenceEdit()
        self.shortcut.setMaximumSequenceLength(1)
        self.shortcut.setClearButtonEnabled(True)
        self.shortcut.setAccessibleName("Show or hide AccountPro shortcut")
        shortcut_row.addWidget(self.shortcut, 1)
        shortcut_row.addWidget(button("Clear", "x", callback=self.shortcut.clear))
        shortcut_row.addWidget(button("Save Shortcut", "check", "primary", self.save_hotkey))
        shortcut_layout.addLayout(shortcut_row)
        self.desktop_card = desktop
        desktop.setEnabled(False)
        layout.addWidget(desktop)
        self.protection_card = ProtectionCard(self.services.protection)
        layout.addWidget(self.protection_card)
        layout.addStretch()
        return scroll_area(area)

    def set_shortcut(self, text):
        self.shortcut.setKeySequence(QKeySequence.fromString(text, QKeySequence.SequenceFormat.PortableText))

    def save_hotkey(self):
        value = self.shortcut.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
        self.hotkey_requested.emit(value)

    def refresh(self):
        self.types.refresh()
        self.statuses.refresh()
        self.refresh_storage()
        catalog = self.services.catalog
        self.theme.setCurrentText(catalog.setting("theme", "Light"))
        self.font.setValue(int(catalog.setting("font_size", "10")))
        self.page_size.setCurrentText(catalog.setting("page_size", "10"))
        self.set_shortcut(catalog.setting("hotkey", DEFAULT_HOTKEY))
        self.protection_card.refresh()

    def refresh_storage(self):
        self.db_size.setText(f"Database size  ·  {file_size(self.paths.database.stat().st_size)}")
        loaded = self.services.demo.exists()
        self.load_demo.setEnabled(not loaded)
        self.remove_demo.setEnabled(loaded)

    def show_data(self):
        self.tabs.setCurrentIndex(2)

    def save_appearance(self):
        self.services.catalog.save_settings({
            "theme": self.theme.currentText(), "font_size": str(self.font.value()),
            "page_size": self.page_size.currentText(),
        })
        self.appearance_changed.emit()
        self.notice.emit("Appearance preferences saved.")

    def run(self, title, work, success, changed=False, reload=False):
        dialog = BackgroundDialog(self, title, work)
        result, error = dialog.execute()
        if error:
            warning(self, error, title)
            return
        if reload:
            self.refresh()
            self.appearance_changed.emit()
            self.desktop_settings_restored.emit()
        else:
            self.refresh_storage()
        (self.data_changed if changed else self.notice).emit(success(result))

    def import_clients(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Import Clients from CSV", "", "CSV files (*.csv)")
        if filename:
            self.run("Importing clients…", lambda: self.services.csv.import_clients(filename),
                     lambda result: f"Imported {result[0]:,} clients. Skipped {result[1]:,} duplicates.", changed=True)

    def export_csv(self, dataset):
        title = "Export Clients to CSV" if dataset == "clients" else "Export Work History to CSV"
        filename, _ = QFileDialog.getSaveFileName(self, title, str(Path.home() / f"{dataset}.csv"), "CSV files (*.csv)")
        if filename:
            export = self.services.csv.export_clients if dataset == "clients" else self.services.csv.export_history
            self.run("Exporting CSV…", lambda: export(filename), lambda count: f"Exported {count:,} rows.")

    def create_backup(self):
        name = self.paths.backups / f"AccountPro-{datetime.now():%Y%m%d-%H%M%S}.zip"
        filename, _ = QFileDialog.getSaveFileName(self, "Create Backup", str(name), "AccountPro backup (*.zip)")
        if filename:
            self.run("Creating backup…", lambda: self.services.backups.create(filename),
                     lambda path: f"Backup saved as {path.name}.")

    def restore_backup(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Restore Backup", str(self.paths.backups), "AccountPro backup (*.zip)",
        )
        if filename and ask(self, "Restore Backup", "Replace the current database, preferences, and documents "
                            "with the contents of this backup?"):
            self.run("Restoring backup…", lambda: self.services.backups.restore(filename),
                     lambda _: "Backup restored.", changed=True, reload=True)

    def load_demo_data(self):
        self.run("Loading demo data…", self.services.demo.load,
                 lambda count: f"Loaded four fictional clients and {count} records.", changed=True)

    def remove_demo_data(self):
        if ask(self, "Remove Demo Data", "Remove the demo clients and every record or file attached to them?"):
            self.run("Removing demo data…", self.services.demo.remove,
                     lambda count: f"Removed {count} demo clients.", changed=True)
