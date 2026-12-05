from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QColorDialog, QComboBox, QLineEdit, QPlainTextEdit, QSpinBox, QWidget

from app.services.catalog_service import RESULT_CATEGORIES
from app.ui.dialogs.forms import FormDialog
from app.ui.widgets.common import button, hbox
from app.ui.widgets.site_icons import TestTypeIconEditor


class CatalogDialog(FormDialog):
    def __init__(self, parent, service, kind, item=None):
        self.service = service
        self.kind = kind
        self.item = item
        item_name = "Test Type" if kind == "type" else "Status"
        super().__init__(
            parent, f"{'Edit' if item else 'Add'} {item_name}",
            "Choose a name and site icon for this test type." if kind == "type" else
            "Choose a name and color for the badge shown in work history.", max_height=490,
        )
        self.name = self.add("Name *", QLineEdit(item["name"] if item else ""))
        color_row = QWidget()
        horizontal = hbox()
        color_row.setLayout(horizontal)
        self.color = QLineEdit(item["color"] if item else "#6941C6")
        self.color.setAccessibleName("Tag color")
        self.color.setMaxLength(7)
        horizontal.addWidget(self.color, 1)
        horizontal.addWidget(button("Choose Color", "palette", callback=self.choose_color))
        self.add("Tag color *", color_row)
        if kind == "type":
            self.site_icon = self.add("Site icon", TestTypeIconEditor(self.name, item["icon_png"] if item else None))
            self.description = self.add("Description", QPlainTextEdit(item["description"] if item else ""))
            self.description.setFixedHeight(75)
            self.order = self.add("Display order", QSpinBox())
            self.order.setRange(-999_999, 999_999)
            default_order = max([row["display_order"] for row in service.list(kind)] + [0]) + 10
            self.order.setValue(item["display_order"] if item else default_order)
        else:
            self.category = self.add("Result category", QComboBox())
            self.category.addItems(RESULT_CATEGORIES)
            self.category.setCurrentText(item["result_category"] if item else "Open")
        self.active = self.add("Availability", QCheckBox("Enabled for new records"))
        self.active.setChecked(bool(item["is_active"]) if item else True)
        self.name.setFocus()

    def choose_color(self):
        color = QColorDialog.getColor(QColor(self.color.text()), self, "Choose Tag Color")
        if color.isValid():
            self.color.setText(color.name().upper())

    def save(self):
        if self.kind == "type":
            args = {"description": self.description.toPlainText(), "display_order": self.order.value(),
                    "icon_png": self.site_icon.changes}
        else:
            args = {"result_category": self.category.currentText()}
        try:
            self.service.save(
                self.kind, self.name.text(), self.color.text(), item_id=self.item["id"] if self.item else None,
                active=self.active.isChecked(), **args,
            )
        except ValueError as error:
            self.invalid(error)
            return
        self.accept()
