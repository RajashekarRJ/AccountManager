from PySide6.QtWidgets import QCheckBox

from app.ui.dialogs.forms import FormDialog
from app.ui.dialogs.record_dialog import date_picker


class DateRangeDialog(FormDialog):
    def __init__(self, parent, date_from, date_to):
        self.result_range = (date_from, date_to)
        super().__init__(parent, "Date Range", "Filter records by the date the test was taken.",
                         "Apply Filter", width=485, max_height=320)
        self.fields = []
        for caption, current in (("From", date_from), ("To", date_to)):
            toggle = QCheckBox(caption)
            toggle.setChecked(bool(current))
            picker = date_picker(current)
            picker.setEnabled(bool(current))
            picker.setAccessibleName(f"{caption} date")
            toggle.toggled.connect(picker.setEnabled)
            self.form.addRow(toggle, picker)
            self.fields.append((toggle, picker))

    def save(self):
        first, last = (picker.date().toString("yyyy-MM-dd") if toggle.isChecked() else ""
                       for toggle, picker in self.fields)
        if first and last and first > last:
            self.invalid("The start date must be on or before the end date.")
            return
        self.result_range = first, last
        self.accept()
