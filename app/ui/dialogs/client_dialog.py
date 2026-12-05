from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QCompleter, QLineEdit, QPlainTextEdit, QSpinBox

from app.models.records import ClientInput
from app.services.client_service import DuplicateClient
from app.ui.dialogs.forms import FormDialog, PdfPicker
from app.ui.widgets.avatar_editor import AvatarEditor
from app.ui.widgets.common import ask
from app.ui.widgets.countries import countries, country_code, flag_icon


class ClientDialog(FormDialog):
    def __init__(self, parent, services, client=None):
        self.services = services
        self.client = client
        self.client_id = client["id"] if client else None
        super().__init__(parent, "Edit Client" if client else "Add Client",
                         "Enter contact details and any authorized support references.",
                         "Save Changes" if client else "Save Client", width=620, max_height=690)
        self.inputs = {}
        self.text_input("full_name", "Full name *", "e.g. Avery Morgan")
        self.text_input("country", "Country *", "e.g. United States")
        country = self.inputs["country"]
        suggestions = QCompleter(sorted(countries().values(), key=str.casefold), country)
        suggestions.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        country.setCompleter(suggestions)
        flag = country.addAction(flag_icon(country_code(country.text())), QLineEdit.ActionPosition.LeadingPosition)
        country.textChanged.connect(lambda text: flag.setIcon(flag_icon(country_code(text))))
        self.avatar_editor = self.add("Client avatar", AvatarEditor(client))
        self.inputs["gender"] = self.add("Gender", QComboBox())
        self.inputs["gender"].addItems(["", "Female", "Male", "Nonbinary", "Prefer not to say", "Self-described"])
        self.inputs["gender"].setEditable(True)
        self.inputs["gender"].setCurrentText(client["gender"] if client else "")
        self.inputs["age"] = self.add("Age", QSpinBox())
        self.inputs["age"].setRange(-1, 130)
        self.inputs["age"].setSpecialValueText("Not specified")
        self.inputs["age"].setValue(client["age"] if client and client["age"] is not None else -1)
        self.text_input("email", "Email", "name@example.com")
        self.text_input("phone", "Phone number", "+1 555 0100")
        self.text_input("location", "Location", "City, region")
        self.text_input("linkedin_url", "LinkedIn URL", "https://www.linkedin.com/in/…")
        self.text_input("anydesk_id", "AnyDesk ID")
        self.text_input("google_remote", "Google Remote Desktop", "Device name or support reference")
        self.text_input("remote_support_reference", "Authorized support reference", "Approval or support ticket ID")
        self.inputs["status"] = self.add("Client status", QComboBox())
        self.inputs["status"].addItems(["Active", "Inactive"])
        self.inputs["status"].setCurrentText(client["status"] if client else "Active")
        resume = ""
        if client:
            resume = next((row["filename"] for row in services.attachments.list(client["id"])
                           if row["document_category"] == "Resume"), "")
        self.resume = self.add("Resume PDF", PdfPicker(current=resume))
        self.notes = self.add("Notes", QPlainTextEdit(client["notes"] if client else ""))
        self.notes.setFixedHeight(74)
        self.inputs["full_name"].setFocus()

    def text_input(self, name, caption, placeholder=""):
        widget = QLineEdit(self.client[name] if self.client else "")
        widget.setPlaceholderText(placeholder)
        self.inputs[name] = self.add(caption, widget)

    def save(self):
        values = {}
        for key, widget in self.inputs.items():
            if isinstance(widget, QSpinBox):
                values[key] = widget.value() if widget.value() >= 0 else None
            elif isinstance(widget, QComboBox):
                values[key] = widget.currentText()
            else:
                values[key] = widget.text()
        client = ClientInput(**values, notes=self.notes.toPlainText())
        try:
            self.client_id = self.services.clients.save(client, self.client_id, self.resume.first,
                                                        avatar=self.avatar_editor.changes)
        except DuplicateClient as error:
            if not ask(self, "Possible duplicate", f"{error}\n\nSave this client anyway?"):
                return
            try:
                self.client_id = self.services.clients.save(client, self.client_id, self.resume.first, True,
                                                            avatar=self.avatar_editor.changes)
            except (ValueError, OSError) as error:
                self.invalid(error)
                return
        except (ValueError, OSError) as error:
            self.invalid(error)
            return
        self.accept()
