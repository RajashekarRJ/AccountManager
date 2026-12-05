from PySide6.QtCore import QDate
from PySide6.QtWidgets import QComboBox, QDateEdit, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget

from app.models.records import HistoryInput
from app.ui.dialogs.forms import FormDialog, PdfPicker
from app.ui.widgets.site_icons import site_icon
from app.ui.widgets.common import (
    button, display_date, label, open_file, open_link, warning,
)


def date_picker(value=None):
    widget = QDateEdit(QDate.fromString(value, "yyyy-MM-dd") if value else QDate.currentDate())
    widget.setCalendarPopup(True)
    widget.setDisplayFormat("dd MMM yyyy")
    return widget


def fill_option(combo, rows, selected=None):
    for row in rows:
        available = row["is_active"] and not row["archived_at"]
        if available or row["id"] == selected:
            caption = row["name"] if available else f"{row['name']} (unavailable)"
            if "icon_png" in row.keys():
                combo.addItem(site_icon(row["name"], row["icon_png"]), caption, row["id"])
            else:
                combo.addItem(caption, row["id"])
    if selected is not None:
        combo.setCurrentIndex(combo.findData(selected))


class RecordDialog(FormDialog):
    def __init__(self, parent, services, client, record=None):
        self.services = services
        self.client = client
        self.record = record
        self.record_id = record["id"] if record else None
        super().__init__(parent, "Edit Record" if record else "Add Record",
                         f"Work history for {client['full_name']}", "Save Record", max_height=610)
        self.types = self.add("Test type *", QComboBox())
        self.title = self.add("Title", QLineEdit(record["title"] if record else ""))
        self.title.setPlaceholderText("Optional")
        self.status = QComboBox()
        fill_option(self.types, services.catalog.list("type"), record["test_type_id"] if record else None)
        fill_option(self.status, services.catalog.list("status"), record["status_id"] if record else None)
        if not record:
            for index in range(self.status.count()):
                if self.status.itemText(index) == "Pending":
                    self.status.setCurrentIndex(index)
                    break
        self.attempt = self.add("Attempt number", QLineEdit())
        self.attempt.setReadOnly(True)
        self.date = self.add("Test date *", date_picker(record["test_date"] if record else None))
        self.add("Status *", self.status)
        current_pdf = ""
        additional = ""
        if record:
            files = services.attachments.list(client["id"], record["id"])
            current_pdf = next((row["filename"] for row in files if row["document_category"] == "Test PDF"), "")
            additional = ", ".join(row["filename"] for row in files if row["document_category"] != "Test PDF")
        self.pdf = self.add("Test PDF", PdfPicker(current=current_pdf))
        self.linkedin = self.add("LinkedIn URL", QLineEdit(record["linkedin_url"] if record else ""))
        self.linkedin.setPlaceholderText("https://www.linkedin.com/in/…")
        self.notes = self.add("Notes", QPlainTextEdit(record["notes"] if record else ""))
        self.notes.setFixedHeight(75)
        self.extra = self.add("Additional attachments", PdfPicker(current=additional, multiple=True))
        self.types.currentIndexChanged.connect(self.update_attempt)
        self.update_attempt()
        if not self.types.count() or not self.status.count():
            self.invalid("Enable at least one test type and status in Settings.")
            self.save_button.setEnabled(False)

    def update_attempt(self):
        type_id = self.types.currentData()
        if self.record and type_id == self.record["test_type_id"]:
            number = self.record["attempt_number"]
        elif type_id is not None:
            number = self.services.history.next_number(self.client["id"], type_id)
        else:
            number = "—"
        self.attempt.setText(str(number))

    def save(self):
        data = HistoryInput(
            test_type_id=self.types.currentData(), status_id=self.status.currentData(),
            test_date=self.date.date().toString("yyyy-MM-dd"), linkedin_url=self.linkedin.text(),
            notes=self.notes.toPlainText(), pdf=self.pdf.first, attachments=self.extra.paths, title=self.title.text(),
        )
        try:
            self.record_id = self.services.history.save(self.client["id"], data, self.record_id)
        except (ValueError, OSError) as error:
            self.invalid(error)
            return
        self.accept()


class ViewRecordDialog(FormDialog):
    def __init__(self, parent, services, record):
        super().__init__(parent, "View Record", f"{record['test_type']} · Attempt {record['attempt_number']}",
                         action=None, max_height=460)
        self.services = services
        for caption, text in (
            ("Title", record["title"] or "—"),
            ("Test date", display_date(record["test_date"])), ("Status", record["status"]),
            ("Notes", record["notes"] or "—"), ("Created", display_date(record["created_at"])),
            ("Updated", display_date(record["updated_at"])),
        ):
            self.add(caption, label(text, wrap=True))
        url = record["linkedin_url"]
        self.add("LinkedIn", button("Open LinkedIn", "linkedin", "link", lambda: open_link(self, url))
                 if url else label("—"))
        files = services.attachments.list(record["client_id"], record["id"])
        if files:
            group = QWidget()
            layout = QVBoxLayout(group)
            layout.setContentsMargins(0, 0, 0, 0)
            for item in files:
                layout.addWidget(button(item["filename"], "file-text", callback=(
                    lambda _checked=False, file_id=item["id"]: self.open_pdf(file_id)
                )))
            self.add("Attachments", group)
        else:
            self.add("Attachments", label("—"))

    def open_pdf(self, file_id):
        try:
            open_file(self, self.services.attachments.open_path(file_id))
        except (ValueError, OSError) as error:
            warning(self, error)
