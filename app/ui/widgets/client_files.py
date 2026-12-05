from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QInputDialog, QVBoxLayout, QWidget

from app.ui.widgets.common import (
    ask, button, display_date, file_size, heading, hbox, label, open_file, warning,
)
from app.ui.widgets.tables import ActionTable, RowsModel, configure_table


class ClientFiles(QWidget):
    changed = Signal(str)

    def __init__(self, services):
        super().__init__()
        self.services = services
        self.client_id = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 13)
        layout.setSpacing(11)
        heading(layout, "Client Files", button("Upload PDF", "upload", "primary", self.upload))
        actions = hbox()
        actions.addWidget(button("Upload Resume", "file-up", callback=lambda: self.upload("Resume")))
        actions.addStretch()
        self.open_button = button("Open", "external-link", callback=self.open_selected)
        self.rename_button = button("Rename", "pencil", callback=self.rename)
        self.remove_button = button("Remove", "trash-2", callback=self.remove)
        for widget in (self.open_button, self.rename_button, self.remove_button):
            actions.addWidget(widget)
        layout.addLayout(actions)
        self.model = RowsModel(
            ("Filename", "Category", "Size", "Added"),
            (lambda row, n: row["filename"], lambda row, n: row["document_category"],
             lambda row, n: file_size(row["file_size"]), lambda row, n: display_date(row["created_at"])),
            {1: lambda row: "#6941C6" if row["document_category"] == "Resume" else "#175CD3"},
        )
        self.table = ActionTable()
        self.table.setAccessibleName("Client PDF files")
        self.table.setModel(self.model)
        configure_table(self.table, (228, 127, 86, 115), True)
        self.table.selectionModel().selectionChanged.connect(self.update_buttons)
        self.table.activated.connect(lambda _index: self.open_selected())
        layout.addWidget(self.table, 1)
        self.count = label("", "muted")
        layout.addWidget(self.count)
        self.update_buttons()

    def refresh(self, client_id):
        self.client_id = client_id
        rows = self.services.attachments.list(client_id)
        self.model.set_rows(rows)
        self.count.setText(f"{len(rows)} PDF {'file' if len(rows) == 1 else 'files'}" if rows else
                           "No documents uploaded for this client.")
        self.update_buttons()

    def selected(self):
        indexes = self.table.selectionModel().selectedRows()
        return self.model.rows[indexes[0].row()] if indexes else None

    def update_buttons(self):
        selected = self.selected() is not None
        for widget in (self.open_button, self.rename_button, self.remove_button):
            widget.setEnabled(selected)

    def upload(self, category="Document"):
        path, _ = QFileDialog.getOpenFileName(self, f"Select {category} PDF", "", "PDF files (*.pdf)")
        if not path:
            return
        if category == "Resume" and any(row["document_category"] == "Resume" for row in self.model.rows):
            if not ask(self, "Replace Resume", "Replace this client’s existing resume PDF?"):
                return
        try:
            self.services.attachments.add(self.client_id, path, category)
        except (ValueError, OSError) as error:
            warning(self, error)
            return
        self.changed.emit("PDF uploaded.")

    def open_selected(self):
        item = self.selected()
        if not item:
            return
        try:
            open_file(self, self.services.attachments.open_path(item["id"]))
        except (ValueError, OSError) as error:
            warning(self, error)

    def rename(self):
        item = self.selected()
        if not item:
            return
        name, accepted = QInputDialog.getText(self, "Rename PDF", "Display filename", text=item["filename"])
        if accepted:
            try:
                self.services.attachments.rename(item["id"], name)
            except (ValueError, OSError) as error:
                warning(self, error)
                return
            self.changed.emit("PDF renamed.")

    def remove(self):
        item = self.selected()
        if not item or not ask(self, "Remove PDF", f"Permanently remove {item['filename']}?"):
            return
        try:
            self.services.attachments.remove(item["id"])
        except (ValueError, OSError) as error:
            warning(self, error)
            return
        self.changed.emit("PDF removed.")
