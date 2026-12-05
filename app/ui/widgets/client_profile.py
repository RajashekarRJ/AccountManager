from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QTabWidget, QVBoxLayout, QWidget

from app.ui import theme
from app.ui.dialogs.support_password import SupportPasswordActions
from app.ui.widgets.client_files import ClientFiles
from app.ui.widgets.common import (
    CLIENT_COLORS, ElidedLabel, avatar, badge, button, display_date, hbox, icon, label,
    open_link, panel, popup_button, scroll_area, status_color,
)
from app.ui.widgets.work_history import WorkHistory
from app.ui.widgets.countries import country_code, flag_icon

CONTACT_FIELDS = (
    ("email", "Email", "mail"), ("phone", "Phone", "phone"), ("location", "Location", "map-pin"),
    ("country", "Country", "globe-2"), ("gender", "Gender", "user-round"), ("age", "Age", "calendar-days"),
)


def client_status(client):
    return "Archived" if client["archived_at"] else client["status"]


def client_color(client):
    return CLIENT_COLORS[(client["id"] - 1) % len(CLIENT_COLORS)]


class ClientProfile(QWidget):
    def __init__(self, services, page_size, edit_action, changed_action):
        super().__init__()
        self.services = services
        self.client_id = None
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(22, 20, 22, 17)
        self.layout.setSpacing(13)
        self.profile, self.profile_content = panel("ProfileCard", margins=(20, 16, 20, 16), spacing=12)
        self.layout.addWidget(self.profile)

        top = QHBoxLayout()
        top.setSpacing(11)
        self.profile_avatar = QWidget()
        self.avatar_layout = hbox(0)
        self.profile_avatar.setLayout(self.avatar_layout)
        top.addWidget(self.profile_avatar)
        title_section = QVBoxLayout()
        title_section.setSpacing(3)
        self.name = ElidedLabel("", "profileName")
        self.name.setAccessibleName("Client full name")
        title_section.addWidget(self.name)
        self.subtitle = ElidedLabel("", "muted")
        title_section.addWidget(self.subtitle)
        top.addLayout(title_section, 1)
        self.badge_wrap = hbox(0)
        top.addLayout(self.badge_wrap)
        top.addWidget(button("Edit Client", "pencil", callback=edit_action))
        more, self.client_menu = popup_button(self)
        top.addWidget(more)
        self.profile_content.addLayout(top)

        divider = QFrame()
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        self.profile_content.addWidget(divider)
        contact_rows = (hbox(13), hbox(13))
        self.contacts = {}
        for index, (key, caption, glyph) in enumerate(CONTACT_FIELDS):
            inner = hbox(7)
            image = label()
            image.setPixmap(icon(glyph).pixmap(15, 15))
            if key == "country":
                self.country_flag = image
            inner.addWidget(image)
            column = QVBoxLayout()
            column.setSpacing(1)
            column.addWidget(label(caption, "micro"))
            value = ElidedLabel()
            value.setAccessibleName(caption)
            column.addWidget(value)
            inner.addLayout(column, 1)
            contact_rows[index // 3].addLayout(inner, 1)
            self.contacts[key] = value
        self.url = ""
        self.link = button("Open LinkedIn", "linkedin", "link", lambda: open_link(self, self.url))
        self.link.setMaximumHeight(26)
        contact_rows[1].addWidget(self.link)
        for contact_row in contact_rows:
            self.profile_content.addLayout(contact_row)

        cards = hbox(12)
        self.metrics = {}
        self.metric_cards = []
        self.metric_marks = []
        self.compact = None
        for key, caption, glyph, color in (
            ("total", "Total test attempts", "clipboard-list", "#6D4DF2"),
            ("last_activity", "Last activity", "calendar-days", "#3B82F6"),
            ("status", "Client status", "badge-check", "#16A34A"),
        ):
            card, column = panel("MetricCard", margins=(14, 14, 14, 14), spacing=0)
            row = hbox(9)
            mark = label()
            mark.setObjectName("MetricIcon")
            mark.setProperty("metric", key)
            mark.setFixedSize(38, 38)
            mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
            mark.setPixmap(icon(glyph, color).pixmap(18, 18))
            self.metric_marks.append(mark)
            self.metric_cards.append(column)
            row.addWidget(mark)
            text = QVBoxLayout()
            text.setSpacing(1)
            text.addWidget(label(caption, "micro"))
            metric = ElidedLabel("—", "metricDate" if key == "last_activity" else "metric")
            metric.setAccessibleName(caption)
            text.addWidget(metric)
            row.addLayout(text, 1)
            column.addLayout(row)
            cards.addWidget(card, 12 if key == "last_activity" else 10)
            self.metrics[key] = metric
        self.layout.addLayout(cards)

        self.tabs = QTabWidget()
        self.tabs.setMovable(False)
        self.history = WorkHistory(services, page_size)
        self.history.changed.connect(changed_action)
        self.details = QWidget()
        self.detail_layout = QVBoxLayout(self.details)
        self.detail_layout.setContentsMargins(12, 12, 12, 12)
        self.detail_layout.setSpacing(12)
        self.files = ClientFiles(services)
        self.files.changed.connect(changed_action)
        for widget, glyph, title in (
            (self.history, "history", "Work History"), (scroll_area(self.details), "user-round", "Details"),
            (self.files, "folder", "Files"),
        ):
            self.tabs.addTab(widget, icon(glyph), title)
        self.layout.addWidget(self.tabs, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.width() < 700
        if compact == self.compact:
            return
        self.compact = compact
        self.layout.setContentsMargins(*((16, 16, 16, 14) if compact else (22, 20, 22, 17)))
        self.layout.setSpacing(10 if compact else 13)
        self.profile_content.setContentsMargins(*((14, 10, 14, 10) if compact else (20, 16, 20, 16)))
        self.profile_content.setSpacing(7 if compact else 12)
        for column, mark in zip(self.metric_cards, self.metric_marks):
            column.setContentsMargins(*((12, 8, 12, 8) if compact else (14, 14, 14, 14)))
            mark.setVisible(not compact)

    def replace(self, layout, widget):
        if layout.count():
            previous = layout.takeAt(0).widget()
            previous.hide()
            previous.deleteLater()
        layout.addWidget(widget)

    def refresh_identity(self, client):
        status = client_status(client)
        self.replace(self.avatar_layout, avatar(client["full_name"], 55, client_color(client), photo=client["avatar_png"]))
        self.replace(self.badge_wrap, badge(status, status_color(status)))

    def display(self, client):
        if self.client_id != client["id"]:
            self.tabs.setCurrentIndex(0)
        self.client_id = client["id"]
        self.refresh_identity(client)
        self.country_flag.setPixmap(flag_icon(country_code(client["country"])).pixmap(19, 15))
        self.country_flag.setToolTip(client["country"])
        self.name.set_value(client["full_name"])
        self.subtitle.set_value(f"Client since {display_date(client['created_at'])}")
        for key, value in self.contacts.items():
            item = client[key]
            value.set_value(str(item) if item is not None and item != "" else "—")
        self.url = client["linkedin_url"]
        self.link.setText("View LinkedIn" if self.url else "No LinkedIn URL")
        self.link.setToolTip(self.url)
        self.link.setEnabled(bool(self.url))
        self.update_summary()
        self.history.set_client(client)
        self.files.refresh(client["id"])
        self.refresh_details(client)

    def update_summary(self):
        summary = self.services.clients.summary(self.client_id)
        self.metrics["total"].set_value(f"{summary['total']:,}")
        self.metrics["last_activity"].set_value(display_date(summary["last_activity"]))
        self.metrics["status"].set_value(summary["status"])

    def refresh_details(self, client):
        while self.detail_layout.count():
            item = self.detail_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.detail_group("Personal Information", [
            ("Full name", client["full_name"]), ("Country", client["country"]), ("Gender", client["gender"]),
            ("Age", client["age"]), ("Email", client["email"]), ("Phone", client["phone"]),
            ("Location", client["location"]), ("LinkedIn URL", client["linkedin_url"]),
            ("Client status", client_status(client)), ("Created", display_date(client["created_at"])),
            ("Updated", display_date(client["updated_at"])),
        ])
        self.detail_group("Authorized Remote Support", [
            ("AnyDesk ID", client["anydesk_id"]), ("Google Remote Desktop", client["google_remote"]),
            ("Support reference", client["remote_support_reference"]),
        ], SupportPasswordActions(self.services.clients, client["id"]))
        self.detail_group("Notes", [("", client["notes"])])
        self.detail_layout.addStretch()

    def detail_group(self, title, entries, actions=None):
        card, layout = panel(margins=(14, 12, 14, 12), spacing=8)
        layout.addWidget(label(title, "section"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        for index, (caption, value) in enumerate(entries):
            column = QVBoxLayout()
            column.setSpacing(2)
            if caption:
                column.addWidget(label(caption, "micro"))
            text = label("—" if value is None or value == "" else value, wrap=True)
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            if caption == "LinkedIn URL" and value:
                text.setTextFormat(Qt.TextFormat.RichText)
                text.setText(f'<a style="color:{theme.color("accent_text")}; text-decoration:none" '
                             f'href="{escape(value, quote=True)}">{escape(value)}</a>')
                text.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
                text.linkActivated.connect(lambda url: open_link(self, url))
            column.addWidget(text)
            grid.addLayout(column, index // 2, index % 2)
            grid.setColumnStretch(index % 2, 1)
        layout.addLayout(grid)
        if actions is not None:
            layout.addWidget(actions)
        self.detail_layout.addWidget(card)
