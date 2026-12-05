from PySide6.QtCore import QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics
from PySide6.QtWidgets import (
    QComboBox, QListWidget, QListWidgetItem, QSplitter, QStackedWidget, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from app.ui import theme
from app.ui.dialogs.client_dialog import ClientDialog
from app.ui.widgets.client_profile import ClientProfile, client_color, client_status
from app.ui.widgets.common import (
    ask, button, hbox, icon, is_dark, label, menu_action, paint_pill, panel, pill_width, readable_color,
    round_photo, search_box, status_color, tinted, warning,
)
from app.ui.widgets.countries import country_code, flag_icon
from app.ui.widgets.pagination import Pagination


class ClientRowDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        name, country, status, color, photo = index.data(Qt.ItemDataRole.UserRole + 1)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        rect = option.rect.adjusted(2, 0, -3, 0)
        fill = theme.color("accent_subtle") if selected else (
            theme.color("surface_hover") if hovered else theme.color("surface")
        )
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setPen(QColor(theme.color("accent_border")) if selected else Qt.PenStyle.NoPen)
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        if selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.color("accent")))
            painter.drawRoundedRect(QRect(rect.left() + 1, rect.top() + 14, 3, rect.height() - 28), 1.5, 1.5)
        bubble = QRect(rect.left() + 12, rect.center().y() - 18, 36, 36)
        image = round_photo(photo, bubble.width())
        if image.isNull():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tinted(color, fill, 0.22 if is_dark() else 0.14)))
            painter.drawEllipse(bubble)
            font = QFont(option.font)
            font.setPixelSize(13)
            font.setWeight(QFont.Weight.Bold)
            painter.setFont(font)
            painter.setPen(QColor(readable_color(color)))
            initials = "".join(part[0] for part in name.split()[:2]).upper()
            painter.drawText(bubble, Qt.AlignmentFlag.AlignCenter, initials)
        else:
            painter.drawPixmap(bubble.topLeft(), image)

        font = QFont(option.font)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        width = pill_width(metrics, status)
        badge_rect = QRect(rect.right() - width - 10, rect.center().y() + 3, width, 24)
        paint_pill(painter, badge_rect, status, status_color(status), fill)
        left = bubble.right() + 11
        text_width = max(0, rect.right() - left - 12)
        painter.setPen(QColor(theme.color("text")))
        painter.drawText(QRect(left, rect.center().y() - metrics.height(), text_width, metrics.height()),
                         Qt.AlignmentFlag.AlignVCenter, metrics.elidedText(name, Qt.TextElideMode.ElideRight, text_width))
        font.setWeight(QFont.Weight.Normal)
        font.setPixelSize(12)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        painter.setPen(QColor(theme.color("text_muted")))
        flag_icon(country_code(country)).paint(painter, QRect(left, rect.center().y() + 3, 16, 12))
        text_width = max(0, badge_rect.left() - left - 29)
        painter.drawText(QRect(left + 21, rect.center().y() + 2, text_width, metrics.height()),
                         Qt.AlignmentFlag.AlignVCenter, metrics.elidedText(country, Qt.TextElideMode.ElideRight, text_width))
        painter.restore()


class ClientsPage(QWidget):
    settings_requested = Signal()
    notice = Signal(str)

    def __init__(self, services, page_size):
        super().__init__()
        self.services = services
        self.current_id = None
        self.custom_split = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(5)
        layout.addWidget(self.splitter)

        sidebar, side = panel("ClientList", margins=(18, 24, 18, 16), spacing=12)
        sidebar.setMinimumWidth(300)
        sidebar.setMaximumWidth(410)
        self.splitter.addWidget(sidebar)
        title = hbox()
        title.addWidget(label("Clients", "pageTitle"))
        title.addStretch()
        title.addWidget(button("Add Client", "plus", "primary", self.edit_client))
        side.addLayout(title)
        side.addWidget(label("Manage clients and their test activity.", "muted", True))
        side.addSpacing(7)
        self.query = search_box("Search clients…")
        self.query.setToolTip("Search name, email, phone, country or location")
        side.addWidget(self.query)
        filter_row = hbox(7)
        self.country = QComboBox()
        self.country.setAccessibleName("Filter by country")
        self.country.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.country.setMinimumContentsLength(9)
        filter_row.addWidget(self.country, 1)
        self.scope = QComboBox()
        self.scope.setAccessibleName("Current or archived clients")
        self.scope.addItems(["Current", "Archived"])
        filter_row.addWidget(self.scope)
        side.addLayout(filter_row)
        self.list_caption = label("DIRECTORY", "eyebrow")
        side.addWidget(self.list_caption)

        self.clients = QListWidget()
        self.clients.setAccessibleName("Clients")
        self.clients.setObjectName("ClientRows")
        self.clients.setItemDelegate(ClientRowDelegate(self.clients))
        self.clients.setMouseTracking(True)
        self.clients.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.clients.setSpacing(4)
        self.clients.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.clients.currentItemChanged.connect(self.select)
        self.list_area = QStackedWidget()
        self.list_area.addWidget(self.clients)
        empty_list = QWidget()
        empty_layout = QVBoxLayout(empty_list)
        empty_layout.setContentsMargins(8, 12, 8, 0)
        self.list_empty = label("", "muted", True)
        empty_layout.addWidget(self.list_empty)
        empty_layout.addStretch()
        self.list_area.addWidget(empty_list)
        side.addWidget(self.list_area, 1)
        self.pager = Pagination(12, "clients")
        self.pager.changed.connect(self.refresh)
        side.addWidget(self.pager)

        self.workspace = QStackedWidget()
        self.workspace.setMinimumWidth(535)
        self.splitter.addWidget(self.workspace)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([348, 1042])
        self.splitter.splitterMoved.connect(self.remember_split)
        self.none = self.empty_view()
        self.workspace.addWidget(self.none)
        self.profile = ClientProfile(services, page_size, lambda: self.edit_client(edit=True), self.update_profile)
        self.workspace.addWidget(self.profile)
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(150)
        self.query.textChanged.connect(lambda: self.debounce.start())
        self.debounce.timeout.connect(self.filter_changed)
        self.country.currentIndexChanged.connect(self.filter_changed)
        self.scope.currentIndexChanged.connect(self.scope_changed)
        self.refresh()

    def remember_split(self):
        self.custom_split = True

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.custom_split:
            width = min(348, max(305, self.width() - 600))
            self.splitter.setSizes([width, self.width() - width - self.splitter.handleWidth()])

    def empty_view(self):
        widget = QWidget()
        outer = QVBoxLayout(widget)
        outer.setContentsMargins(22, 22, 22, 22)
        outer.addStretch()
        card, layout = panel(margins=(23, 22, 23, 22), spacing=12, shadow=True)
        card.setMaximumWidth(530)
        mark = label()
        mark.setObjectName("EmptyMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(58, 58)
        mark.setPixmap(icon("users-round", "#633CF1").pixmap(25, 25))
        layout.addWidget(mark, 0, Qt.AlignmentFlag.AlignHCenter)
        self.empty_title = label("No clients yet", "section", True)
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty_title)
        self.empty_text = label("Add your first client to start logging test attempts and storing documents.", "muted", True)
        self.empty_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty_text)
        row = hbox()
        row.addStretch()
        self.empty_add = button("Add Client", "plus", "primary", self.edit_client)
        row.addWidget(self.empty_add)
        self.empty_demo = button("Demo Data Settings", "settings", callback=self.settings_requested.emit)
        row.addWidget(self.empty_demo)
        row.addStretch()
        layout.addLayout(row)
        outer.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch()
        return widget

    def archived(self):
        return self.scope.currentIndex() == 1

    def scope_changed(self):
        self.country.blockSignals(True)
        self.country.setCurrentIndex(0)
        self.country.blockSignals(False)
        self.filter_changed()

    def filter_changed(self):
        self.pager.page = 0
        self.refresh()

    def populate_countries(self):
        current = self.country.currentData()
        self.country.blockSignals(True)
        self.country.clear()
        self.country.addItem("All countries", "")
        for country in self.services.clients.countries(self.archived()):
            self.country.addItem(country, country)
        self.country.setCurrentIndex(max(0, self.country.findData(current)))
        self.country.blockSignals(False)

    def refresh(self, select_id=None):
        self.populate_countries()
        desired = select_id if select_id is not None else self.current_id
        page = self.pager.page
        size = self.pager.size
        rows, total = self.services.clients.search(
            self.query.text(), self.country.currentData(), self.archived(), size, page * size,
        )
        self.pager.update_count(total)
        self.list_caption.setText(f"{'ARCHIVED' if self.archived() else 'DIRECTORY'}  ·  {total:,}")
        if page != self.pager.page:
            self.refresh(select_id)
            return
        self.clients.blockSignals(True)
        self.clients.clear()
        selected = None
        for row in rows:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, row["id"])
            item.setData(Qt.ItemDataRole.UserRole + 1,
                         (row["full_name"], row["country"], client_status(row), client_color(row), row["avatar_png"]))
            item.setText(row["full_name"])
            item.setSizeHint(QSize(235, 76))
            item.setToolTip(f"{row['full_name']} · {row['country']} · {client_status(row)}")
            self.clients.addItem(item)
            if row["id"] == desired:
                selected = item
        selected = selected or self.clients.item(0)
        self.clients.setCurrentItem(selected)
        self.clients.blockSignals(False)
        self.list_empty.setText("No matching clients." if self.query.text() or self.country.currentData() else
                                "No archived clients." if self.archived() else "No clients have been added.")
        self.list_area.setCurrentIndex(0 if rows else 1)
        self.select(selected)

    def select(self, item, _previous=None):
        self.current_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if self.current_id is None:
            filtered = bool(self.query.text() or self.country.currentData())
            self.empty_title.setText("No matching clients" if filtered else
                                     "No archived clients" if self.archived() else "No clients yet")
            self.empty_text.setText(
                "Try a different search or country filter." if filtered else
                "Archived clients appear here. You can restore them at any time." if self.archived() else
                "Add your first client to start logging test attempts and storing documents."
            )
            self.empty_add.setVisible(not self.archived())
            self.empty_demo.setVisible(not self.archived() and not filtered)
            self.workspace.setCurrentWidget(self.none)
            return
        row = self.services.clients.get(self.current_id)
        self.profile.display(row)
        self.workspace.setCurrentWidget(self.profile)
        menu = self.profile.client_menu
        menu.clear()
        archived = bool(row["archived_at"])
        menu_action(menu, "Restore client" if archived else "Archive client", "rotate-ccw" if archived else "archive",
                    lambda: self.archive_client(row, not archived))
        menu.addSeparator()
        menu_action(menu, "Delete client", "trash-2", lambda: self.delete_client(row))

    def update_profile(self, message):
        if self.current_id:
            self.profile.update_summary()
            self.profile.files.refresh(self.current_id)
            self.profile.history.refresh()
        self.notice.emit(message)

    def reset_filters(self, archived):
        widgets = (self.query, self.country, self.scope)
        for widget in widgets:
            widget.blockSignals(True)
        self.query.clear()
        self.country.setCurrentIndex(0)
        self.scope.setCurrentIndex(int(archived))
        for widget in widgets:
            widget.blockSignals(False)
        self.debounce.stop()
        self.pager.page = 0

    def reveal(self, client_id, archived=False):
        self.reset_filters(archived)
        index = self.services.clients.position(client_id, archived)
        self.pager.page = index // self.pager.size
        self.refresh(client_id)

    def edit_client(self, edit=False):
        client = self.services.clients.get(self.current_id) if edit else None
        dialog = ClientDialog(self, self.services, client)
        if dialog.exec():
            self.reveal(dialog.client_id, bool(client and client["archived_at"]))
            self.notice.emit("Client changes saved." if client else "Client added.")

    def archive_client(self, client, archived):
        if archived and not ask(self, "Archive Client", f"Archive {client['full_name']}? You can restore this client later."):
            return
        self.services.clients.archive(client["id"], archived)
        self.reveal(client["id"], archived)
        self.notice.emit("Client archived." if archived else "Client restored.")

    def delete_client(self, client):
        if not ask(self, "Delete Client", f"Permanently delete {client['full_name']} and all their test history and documents?"):
            return
        try:
            self.services.clients.delete(client["id"])
        except (ValueError, OSError) as error:
            warning(self, error)
            return
        self.refresh()
        self.notice.emit("Client deleted.")
