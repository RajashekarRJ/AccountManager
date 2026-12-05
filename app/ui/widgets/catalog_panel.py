from PySide6.QtCore import QSize, QSortFilterProxyModel, Qt, Signal
from PySide6.QtWidgets import QHeaderView, QMenu, QVBoxLayout, QWidget

from app.ui.dialogs.catalog_dialog import CatalogDialog
from app.ui.widgets.common import ask, button, heading, label, menu_action, status_color
from app.ui.widgets.tables import ActionTable, RowsModel, configure_table
from app.ui.widgets.site_icons import site_icon


def availability(row):
    return "Archived" if row["archived_at"] else "Enabled" if row["is_active"] else "Disabled"


class CatalogPanel(QWidget):
    changed = Signal(str)

    def __init__(self, catalog, kind):
        super().__init__()
        self.catalog = catalog
        self.kind = kind
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        type_list = kind == "type"
        name = "Test Type" if type_list else "Status"
        heading(layout, "Test Types" if type_list else "Status Options",
                button(f"Add {name}", "plus", "primary", self.edit))
        layout.addWidget(label(
            "Set the order and labels available when recording an attempt." if type_list else
            "Manage the outcomes available when recording an attempt.", "muted", True,
        ))
        headers = ("Name", "Tag Color", "Description", "Order", "Total Attempts", "Availability", "Actions") if type_list else (
            "Name", "Tag Color", "Result Category", "Total Attempts", "Availability", "Actions",
        )
        extra = [lambda row, n: row["description"] or "—", lambda row, n: row["display_order"]] if type_list else [
            lambda row, n: row["result_category"],
        ]
        self.state_column = len(headers) - 2
        self.model = RowsModel(
            headers, (lambda row, n: row["name"], lambda row, n: row["color"], *extra,
                      lambda row, n: row["attempts"], lambda row, n: availability(row), lambda row, n: ""),
            {1: lambda row: row["color"], self.state_column: lambda row: status_color(availability(row))},
            {self.state_column + 1: lambda row: "ellipsis"},
            icons={0: lambda row: site_icon(row["name"], row["icon_png"])} if type_list else None,
        )
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.table = ActionTable()
        self.table.setAccessibleName("Test type settings" if type_list else "Test status settings")
        self.table.setModel(self.proxy)
        self.table.setIconSize(QSize(24, 24))
        configure_table(self.table, (170, 115, 240, 74, 126, 116, 80) if type_list else (170, 115, 215, 134, 127, 80))
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(3 if type_list else 0, Qt.SortOrder.AscendingOrder)
        self.table.clicked.connect(self.clicked)
        self.table.activated.connect(self.activated)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        layout.addWidget(self.table, 1)
        self.refresh()

    def refresh(self):
        self.model.set_rows(self.catalog.list(self.kind))

    def edit(self, row=None):
        if CatalogDialog(self, self.catalog, self.kind, row).exec():
            self.refresh()
            self.changed.emit("Test type saved." if self.kind == "type" else "Status saved.")

    def source_row(self, index):
        return self.model.rows[self.proxy.mapToSource(index).row()]

    def clicked(self, index):
        if index.column() == self.state_column + 1:
            self.actions(self.source_row(index), self.table.visualRect(index).bottomLeft())

    def activated(self, index):
        if index.column() == self.state_column + 1:
            self.clicked(index)
        else:
            self.edit(self.source_row(index))

    def context_menu(self, point):
        index = self.table.indexAt(point)
        if index.isValid():
            self.actions(self.source_row(index), point)

    def actions(self, row, point):
        menu = QMenu(self)
        menu_action(menu, "Edit", "pencil", lambda: self.edit(row))
        archived = bool(row["archived_at"])
        menu_action(menu, "Restore" if archived else "Archive", "rotate-ccw" if archived else "archive",
                    lambda: self.archive(row, not archived))
        menu.exec(self.table.viewport().mapToGlobal(point))

    def archive(self, row, archived):
        if archived and not ask(self, "Archive Option",
                                f"Archive {row['name']}? Existing records will keep this option."):
            return
        self.catalog.archive(self.kind, row["id"], archived)
        self.refresh()
        self.changed.emit(f"{row['name']} {'archived' if archived else 'restored'}.")
