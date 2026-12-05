from PySide6.QtWidgets import QLineEdit, QWidget

from app.ui.dialogs.forms import FormDialog
from app.ui.widgets.common import ask, button, hbox, label, warning


class PasswordDialog(FormDialog):
    def __init__(self, parent, service, client_id, password=None):
        self.service = service
        self.client_id = client_id
        viewing = password is not None
        super().__init__(parent, "View Support Password" if viewing else "Set Support Password",
                         "Stored in Windows Credential Manager for approved client support.",
                         None if viewing else "Save Password", width=485, max_height=245)
        row = QWidget()
        layout = hbox(6)
        row.setLayout(layout)
        self.password = QLineEdit(password or "")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setAccessibleName("Support password or PIN")
        self.password.setReadOnly(viewing)
        layout.addWidget(self.password, 1)
        self.reveal = button("Show", "eye", callback=self.toggle_visibility)
        self.reveal.setAutoDefault(False)
        layout.addWidget(self.reveal)
        self.add("Password or PIN", row)
        self.password.setFocus()

    def toggle_visibility(self):
        show = self.password.echoMode() == QLineEdit.EchoMode.Password
        self.password.setEchoMode(QLineEdit.EchoMode.Normal if show else QLineEdit.EchoMode.Password)
        self.reveal.setText("Hide" if show else "Show")

    def save(self):
        try:
            self.service.set_support_password(self.client_id, self.password.text())
        except (ValueError, OSError) as error:
            self.invalid(error)
            return
        self.accept()


class SupportPasswordActions(QWidget):
    def __init__(self, service, client_id):
        super().__init__()
        self.service = service
        self.client_id = client_id
        layout = hbox()
        self.setLayout(layout)
        self.state = label("", "muted", True)
        self.edit_button = button("Set Password", "shield-check", callback=self.edit)
        self.view_button = button("View Password", "eye", callback=self.view)
        self.remove_button = button("Remove", "trash-2", callback=self.remove)
        layout.addWidget(self.state, 1)
        for action in (self.edit_button, self.view_button, self.remove_button):
            layout.addWidget(action)
        self.refresh()

    def refresh(self):
        available = self.service.credentials.available
        exists = False
        message = "Windows Credential Manager is unavailable."
        if available:
            try:
                exists = self.service.has_support_password(self.client_id)
                message = "Password saved." if exists else "No password saved."
            except (ValueError, OSError):
                available = False
        self.state.setText(message)
        self.edit_button.setEnabled(available)
        self.edit_button.setText("Change Password" if exists else "Set Password")
        self.view_button.setEnabled(exists)
        self.remove_button.setEnabled(exists)

    def edit(self):
        if PasswordDialog(self, self.service, self.client_id).exec():
            self.refresh()

    def view(self):
        try:
            password = self.service.support_password(self.client_id)
        except (OSError, ValueError) as error:
            warning(self, error)
            return
        if password is not None:
            PasswordDialog(self, self.service, self.client_id, password).exec()
        self.refresh()

    def remove(self):
        if ask(self, "Remove Support Password", "Remove the saved support password or PIN from Windows Credential Manager?"):
            try:
                self.service.remove_support_password(self.client_id)
            except (OSError, ValueError) as error:
                warning(self, error)
        self.refresh()
