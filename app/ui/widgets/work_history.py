from PySide6.QtCore import QEvent, QSize, Qt, Signal, QTimer
from PySide6.QtWidgets import QComboBox, QGridLayout, QMenu, QVBoxLayout, QWidget

from app.models.records import HistoryFilter
from app.ui.dialogs.date_range import DateRangeDialog
from app.ui.dialogs.record_dialog import RecordDialog, ViewRecordDialog
from app.ui.widgets.common import (
    ask, button, display_date, heading, label, menu_action, open_file, open_link, search_box, warning,
)
from app.ui.widgets.pagination import Pagination
from app.ui.widgets.tables import ActionTable, RowsModel, configure_table
from app.ui.widgets.site_icons import site_icon

PDF_COLUMN = 5
LINKEDIN_COLUMN = 6
TITLE_COLUMN = 8
ACTIONS_COLUMN = 9


class WorkHistory(QWidget):
    changed = Signal(str)

    def __init__(self, services, page_size):
        super().__init__()
        self.services = services
        self.client = None
        self.date_from = self.date_to = ""
        self.sort = 3
        self.descending = True
        self.narrow = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 13)
        layout.setSpacing(11)
        self.add = button("Add Record", "plus", "primary", self.edit)
        heading(layout, "Work History", self.add)

        self.filters = QGridLayout()
        self.filters.setSpacing(8)
        self.types = QComboBox()
        self.types.setAccessibleName("Filter by test type")
        self.statuses = QComboBox()
        self.statuses.setAccessibleName("Filter by status")
        for combo in (self.types, self.statuses):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(0)
            combo.currentIndexChanged.connect(self.filter_changed)
            combo.currentTextChanged.connect(combo.setToolTip)
        self.dates = button("Date range", "calendar-days", callback=self.date_range)
        self.query = search_box("Search records…")
        self.query.setMinimumWidth(99)
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(140)
        self.query.textChanged.connect(lambda: self.debounce.start())
        self.debounce.timeout.connect(self.filter_changed)
        self.reload = button("", "refresh-cw", "compact", self.refresh_all, "Refresh work history")
        layout.addLayout(self.filters)
        self.arrange_filters(False)

        self.model = RowsModel(
            ("No.", "Test Type", "Attempt", "Date", "Status", "PDF", "LinkedIn URL", "Notes", "Title", "Actions"),
            (
                lambda row, n: n, lambda row, n: row["test_type"], lambda row, n: f"#{row['attempt_number']}",
                lambda row, n: display_date(row["test_date"]), lambda row, n: row["status"],
                lambda row, n: "View PDF" if row["pdf_id"] else "—",
                lambda row, n: "View Link" if row["linkedin_url"] else "—",
                lambda row, n: row["notes"] or "—", lambda row, n: row["title"] or "—", lambda row, n: "",
            ),
            {4: lambda row: row["status_color"]},
            {PDF_COLUMN: lambda row: "file-text" if row["pdf_id"] else None,
             LINKEDIN_COLUMN: lambda row: "external-link" if row["linkedin_url"] else None, ACTIONS_COLUMN: lambda row: "ellipsis"},
            icons={1: lambda row: site_icon(row["test_type"], row["type_icon_png"])},
            icon_only=(1,),
        )
        self.table = ActionTable()
        self.table.setAccessibleName("Client work history")
        self.table.setModel(self.model)
        self.table.setIconSize(QSize(26, 26))
        configure_table(self.table, (48, 91, 75, 106, 122, 90, 99, 168, 180, 64))
        header = self.table.horizontalHeader()
        # Show the title beside the test type while preserving the existing sort indices.
        header.moveSection(header.visualIndex(TITLE_COLUMN), 2)
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.setSortIndicator(self.sort, Qt.SortOrder.DescendingOrder)
        header.sectionClicked.connect(self.sort_by)
        self.table.clicked.connect(self.cell_clicked)
        self.table.activated.connect(self.activate_row)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        table_container = QWidget()
        table_layout = QGridLayout(table_container)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.addWidget(self.table, 0, 0)
        self.empty = label("", "tableEmpty", True)
        self.empty.setMaximumWidth(340)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        table_layout.addWidget(self.empty, 0, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(table_container, 1)
        self.pager = Pagination(page_size, "records", True)
        self.pager.changed.connect(self.refresh)
        layout.addWidget(self.pager)

    def arrange_filters(self, narrow):
        if self.narrow == narrow:
            return
        self.narrow = narrow
        widgets = (self.types, self.statuses, self.dates, self.query, self.reload)
        for widget in widgets:
            self.filters.removeWidget(widget)
        for column in range(5):
            self.filters.setColumnStretch(column, 0)
        for widget, location in zip(widgets, (
            ((0, 0), (0, 1), (0, 2), (1, 0, 1, 3), (1, 3))
            if narrow else ((0, 0), (0, 1), (0, 2), (0, 3), (0, 4))
        )):
            self.filters.addWidget(widget, *location)
        self.filters.setColumnStretch(2 if narrow else 3, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_filters()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange and hasattr(self, "reload"):
            self.fit_filters()

    def fit_filters(self):
        for combo, caption in ((self.types, "All test types"), (self.statuses, "All statuses")):
            combo.setFixedWidth(max(126, combo.fontMetrics().horizontalAdvance(caption) + 70))
        minimum = (self.types.width() + self.statuses.width() + self.query.minimumWidth()
                   + self.dates.sizeHint().width() + self.reload.sizeHint().width())
        stacked = self.width() < minimum + 64
        self.arrange_filters(stacked)
        self.query.setPlaceholderText("Search" if not stacked and self.width() < 660 else "Search records…")

    def set_client(self, client):
        changed = self.client is None or self.client["id"] != client["id"]
        self.client = client
        if changed:
            self.query.blockSignals(True)
            self.query.clear()
            self.query.blockSignals(False)
            self.date_from = self.date_to = ""
            self.dates.setText("Date range")
            self.dates.setToolTip("")
            self.fit_filters()
            self.pager.page = 0
        self.populate_options(preserve=not changed)
        self.refresh()

    def populate_options(self, preserve=True):
        for combo, kind, title in ((self.types, "type", "All test types"), (self.statuses, "status", "All statuses")):
            previous = combo.currentData() if preserve else None
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(title, None)
            for item in self.services.catalog.list(kind):
                if kind == "type":
                    combo.addItem(site_icon(item["name"], item["icon_png"]), item["name"], item["id"])
                else:
                    combo.addItem(item["name"], item["id"])
            combo.setCurrentIndex(max(0, combo.findData(previous)))
            combo.blockSignals(False)
            combo.setToolTip(combo.currentText())

    def refresh_all(self):
        self.populate_options()
        self.refresh()
        self.changed.emit("Work history refreshed.")

    def refresh(self):
        if self.client is None:
            return
        filters = HistoryFilter(
            self.types.currentData(), self.statuses.currentData(), self.date_from, self.date_to, self.query.text(),
        )
        page = self.pager.page
        size = self.pager.size
        rows, total = self.services.history.list(self.client["id"], filters, self.sort, self.descending, size, page * size)
        self.pager.update_count(total)
        if page != self.pager.page:
            self.refresh()
            return
        self.model.set_rows(rows, page * size)
        self.empty.setText("No records match these filters." if filters != HistoryFilter() else
                           "No test records yet. Choose Add Record to log an attempt.")
        self.empty.setVisible(not rows)
        can_add = not self.client["archived_at"]
        self.add.setEnabled(can_add)
        self.add.setToolTip("" if can_add else "Restore this client before adding records.")

    def filter_changed(self):
        self.pager.page = 0
        self.refresh()

    def date_range(self):
        dialog = DateRangeDialog(self, self.date_from, self.date_to)
        if dialog.exec():
            self.date_from, self.date_to = dialog.result_range
            self.dates.setText("Date range set" if self.date_from or self.date_to else "Date range")
            self.dates.setToolTip(
                f"{display_date(self.date_from) if self.date_from else 'Any start'} to "
                f"{display_date(self.date_to) if self.date_to else 'Any end'}"
            )
            self.fit_filters()
            self.filter_changed()

    def sort_by(self, column):
        header = self.table.horizontalHeader()
        if column != ACTIONS_COLUMN:
            self.descending = not self.descending if column == self.sort else column == 3
            self.sort = column
            self.filter_changed()
        header.setSortIndicator(self.sort, Qt.SortOrder.DescendingOrder if self.descending else Qt.SortOrder.AscendingOrder)

    def edit(self, record=None):
        dialog = RecordDialog(self, self.services, self.client, record)
        if dialog.exec():
            if record is None:
                self.pager.page = 0
            self.refresh()
            self.changed.emit("Record saved.")

    def view(self, row):
        ViewRecordDialog(self, self.services, row).exec()

    def delete(self, row):
        if not ask(self, "Delete Record", f"Delete {row['test_type']} attempt #{row['attempt_number']} "
                   "and its PDF attachments? This is permanent."):
            return
        try:
            self.services.history.delete(row["id"])
        except (ValueError, OSError) as error:
            warning(self, error)
            return
        self.refresh()
        self.changed.emit("Record deleted.")

    def open_pdf(self, row):
        try:
            open_file(self, self.services.attachments.open_path(row["pdf_id"]))
        except (ValueError, OSError) as error:
            warning(self, error)

    def cell_clicked(self, index):
        row = self.model.rows[index.row()]
        if index.column() == PDF_COLUMN and row["pdf_id"]:
            self.open_pdf(row)
        elif index.column() == LINKEDIN_COLUMN and row["linkedin_url"]:
            open_link(self, row["linkedin_url"])
        elif index.column() == ACTIONS_COLUMN:
            self.actions(row, self.table.visualRect(index).bottomLeft())

    def activate_row(self, index):
        if index.column() not in (PDF_COLUMN, LINKEDIN_COLUMN, ACTIONS_COLUMN):
            self.view(self.model.rows[index.row()])
        elif self.table.hasFocus():
            self.cell_clicked(index)

    def context_menu(self, point):
        index = self.table.indexAt(point)
        if index.isValid():
            self.actions(self.model.rows[index.row()], point)

    def actions(self, row, position):
        menu = QMenu(self)
        menu_action(menu, "View record", "eye", lambda: self.view(row))
        menu_action(menu, "Edit record", "pencil", lambda: self.edit(row))
        menu_action(menu, "Open PDF", "file-text", lambda: self.open_pdf(row), bool(row["pdf_id"]))
        menu_action(menu, "Open LinkedIn URL", "linkedin", lambda: open_link(self, row["linkedin_url"]), bool(row["linkedin_url"]))
        menu.addSeparator()
        menu_action(menu, "Delete record", "trash-2", lambda: self.delete(row))
        menu.exec(self.table.viewport().mapToGlobal(position))
