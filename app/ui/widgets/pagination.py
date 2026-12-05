from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QSizePolicy, QWidget

from app.config import PAGE_SIZES
from app.ui.widgets.common import button, hbox, label


class Pagination(QWidget):
    changed = Signal()

    def __init__(self, size, item_name, selectable=False):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.page = 0
        self.size = size
        self.pages = 1
        self.item_name = item_name
        row = hbox(6)
        self.setLayout(row)
        self.counter = label("", "muted")
        row.addWidget(self.counter)
        row.addStretch()
        self.selector = QComboBox()
        if selectable:
            for count in PAGE_SIZES:
                self.selector.addItem(str(count), count)
            self.selector.setAccessibleName("Records per page")
            self.selector.setToolTip("Records per page")
            self.selector.setCurrentIndex(self.selector.findData(size))
            self.selector.currentIndexChanged.connect(self.change_size)
            row.addWidget(label("Rows", "muted"))
            row.addWidget(self.selector)
            row.addSpacing(8)
        self.previous = button("", "chevron-left", "compact", lambda: self.move(-1), "Previous page")
        self.next = button("", "chevron-right", "compact", lambda: self.move(1), "Next page")
        self.current = label("", "page")
        row.addWidget(self.previous)
        row.addWidget(self.current)
        row.addWidget(self.next)
        self.update_count(0)

    def update_count(self, total):
        self.pages = max(1, (total + self.size - 1) // self.size)
        self.page = min(self.page, self.pages - 1)
        first = self.page * self.size + 1
        last = min(total, first + self.size - 1)
        self.counter.setText(f"{first}–{last} of {total:,} {self.item_name}" if total else f"0 {self.item_name}")
        self.current.setText(str(self.page + 1))
        self.current.setToolTip(f"Page {self.page + 1} of {self.pages}")
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(self.page + 1 < self.pages)

    def move(self, direction):
        self.page += direction
        self.changed.emit()

    def set_size(self, size):
        self.selector.setCurrentIndex(self.selector.findData(size))

    def change_size(self):
        self.size = self.selector.currentData()
        self.page = 0
        self.changed.emit()
