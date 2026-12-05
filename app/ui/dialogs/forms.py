from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QFormLayout, QFrame, QLineEdit, QSizePolicy, QVBoxLayout, QWidget,
)

from app.ui.widgets.common import button, hbox, label, scroll_area


class FormDialog(QDialog):
    def __init__(self, parent, title, description, action="Save", width=550, max_height=680):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(min(width, 480))
        self.resize(width, max_height)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(13)
        header = QVBoxLayout()
        header.setSpacing(3)
        header.addWidget(label(title, "dialogTitle"))
        header.addWidget(label(description, "muted", True))
        layout.addLayout(header)
        form_widget = QWidget()
        self.form = QFormLayout(form_widget)
        self.form.setContentsMargins(0, 5, 8, 5)
        self.form.setVerticalSpacing(10)
        self.form.setHorizontalSpacing(16)
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.scroller = scroll_area(form_widget)
        # QScrollArea paints its viewport and content with the window color; let the dialog surface show through.
        self.scroller.viewport().setAutoFillBackground(False)
        form_widget.setAutoFillBackground(False)
        layout.addWidget(self.scroller, 1)
        self.error = label("", "error", True)
        self.error.hide()
        layout.addWidget(self.error)
        divider = QFrame()
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        layout.addWidget(divider)
        footer = hbox()
        footer.addStretch()
        self.cancel_button = button("Cancel" if action else "Close", callback=self.reject)
        footer.addWidget(self.cancel_button)
        if action:
            self.save_button = button(action, kind="primary", callback=self.save)
            self.save_button.setDefault(True)
            footer.addWidget(self.save_button)
        layout.addLayout(footer)

    def add(self, title, control):
        self.form.addRow(title, control)
        control.setAccessibleName(title.rstrip(" *"))
        return control

    def invalid(self, error):
        self.error.setText(str(error))
        self.error.show()


class PdfPicker(QWidget):
    def __init__(self, caption="Choose PDF", current="", multiple=False):
        super().__init__()
        self.paths = []
        self.multiple = multiple
        self.current = current
        row = hbox(6)
        self.setLayout(row)
        self.value = QLineEdit(current)
        self.value.setReadOnly(True)
        self.value.setPlaceholderText("No file selected")
        self.value.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row.addWidget(self.value, 1)
        choose = button(caption, "upload", callback=self.choose)
        choose.setAutoDefault(False)
        row.addWidget(choose)
        self.clear_button = button("", "x", "compact", self.reset, "Clear selected upload")
        self.clear_button.setAutoDefault(False)
        self.clear_button.hide()
        row.addWidget(self.clear_button)

    def choose(self):
        if self.multiple:
            sources, _ = QFileDialog.getOpenFileNames(self, "Select PDF attachments", "", "PDF files (*.pdf)")
        else:
            filename, _ = QFileDialog.getOpenFileName(self, "Select PDF", "", "PDF files (*.pdf)")
            sources = [filename] if filename else []
        if sources:
            from pathlib import Path
            self.paths = [Path(source) for source in sources]
            self.value.setText(", ".join(source.name for source in self.paths))
            self.value.setToolTip(self.value.text())
            self.clear_button.show()

    def reset(self):
        self.paths = []
        self.value.setText(self.current)
        self.value.setToolTip(self.current)
        self.clear_button.hide()

    @property
    def first(self):
        return self.paths[0] if self.paths else None
