from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRect, QRectF, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
    QLineEdit, QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from app.config import RESOURCES
from app.ui import theme
from app.ui.theme import is_dark  # noqa: F401  (re-exported for existing imports)
from app.utils.validation import web_url

MUTED = "#64748B"  # stroke color baked into the bundled SVG icons
LINK_ICON = "#7C5CFA"  # readable on both light and dark surfaces
CLIENT_COLORS = ("#6538DE", "#1669C9", "#087E75", "#B54753", "#A35D11")


@lru_cache(maxsize=160)
def icon_pixmaps(name, color):
    path = RESOURCES / "icons" / (name + ".svg")
    renderer = QSvgRenderer(QByteArray(path.read_bytes().replace(MUTED.encode(), color.encode())))
    pixmaps = []
    for size in (16, 18, 20, 24, 32):
        image = QPixmap(size * 2, size * 2)
        image.fill(Qt.GlobalColor.transparent)
        with QPainter(image) as painter:
            renderer.render(painter)
        image.setDevicePixelRatio(2)
        pixmaps.append(image)
    return tuple(pixmaps)


@lru_cache(maxsize=160)
def icon(name, color=None):
    if color is None:
        return QIcon(str(RESOURCES / "icons" / (name + ".svg")))
    result = QIcon()
    for image in icon_pixmaps(name, color):
        result.addPixmap(image)
    return result


@lru_cache(maxsize=32)
def state_icon(name, off_color, on_color):
    """An icon that switches color when its checkable button is checked."""
    result = QIcon()
    for state, color in ((QIcon.State.Off, off_color), (QIcon.State.On, on_color)):
        for image in icon_pixmaps(name, color):
            for mode in (QIcon.Mode.Normal, QIcon.Mode.Active, QIcon.Mode.Selected):
                result.addPixmap(image, mode, state)
    return result


def label(text="", role=None, wrap=False):
    widget = QLabel(str(text))
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if role:
        widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    return widget


def button(text, name=None, kind="", callback=None, tooltip=""):
    widget = QPushButton(text)
    widget.setProperty("kind", kind)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if name:
        if kind == "nav":
            widget.setIcon(state_icon(name, theme.LIGHT["sidebar_text"], theme.LIGHT["sidebar_text_active"]))
        else:
            color = "#FFFFFF" if kind == "primary" else LINK_ICON if kind == "link" else None
            widget.setIcon(icon(name, color))
        widget.setIconSize(QSize(17, 17))
    if tooltip:
        widget.setToolTip(tooltip)
        if not text:
            widget.setAccessibleName(tooltip)
    if callback:
        widget.clicked.connect(lambda: callback())
    return widget


def search_box(placeholder):
    widget = QLineEdit()
    widget.setPlaceholderText(placeholder)
    widget.setAccessibleName(placeholder)
    widget.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
    widget.setClearButtonEnabled(True)
    widget.setMinimumWidth(110)
    return widget


def panel(name="Card", margins=(18, 16, 18, 16), spacing=12, shadow=False):
    frame = QFrame()
    frame.setObjectName(name)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    if shadow:
        effect = QGraphicsDropShadowEffect(frame)
        effect.setBlurRadius(16)
        effect.setOffset(0, 1)
        effect.setColor(QColor(16, 24, 40, 14))
        frame.setGraphicsEffect(effect)
    return frame, layout


def hbox(spacing=8):
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(spacing)
    return row


def heading(layout, title, action=None):
    row = hbox()
    row.addWidget(label(title, "section"))
    row.addStretch()
    if action:
        row.addWidget(action)
    layout.addLayout(row)


def scroll_area(widget):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidget(widget)
    return scroll


def tinted(color, background=None, weight=None):
    foreground = QColor(color)
    background = QColor(background or theme.color("surface"))
    if weight is None:
        weight = 0.18 if is_dark() else 0.10
    return QColor(*(round(a * weight + b * (1 - weight)) for a, b in zip(
        foreground.getRgb()[:3], background.getRgb()[:3],
    ))).name()


def readable_color(color):
    return tinted("#FFFFFF", color, 0.58) if is_dark() else tinted("#000000", color, 0.22)


def dot_color(color):
    return tinted("#FFFFFF", color, 0.25) if is_dark() else color


def pill_width(metrics, text):
    return metrics.horizontalAdvance(text) + 30


class Badge(QWidget):
    """A status pill: a colored dot followed by the label, on a soft tint of the same color."""

    def __init__(self, text, color):
        super().__init__()
        self.value = str(text)
        self.color = color
        self.setAccessibleName(self.value)
        self.setToolTip(self.value)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def text(self):
        return self.value

    def pill_font(self):
        font = self.font()
        font.setWeight(QFont.Weight.DemiBold)
        return font

    def sizeHint(self):
        metrics = QFontMetrics(self.pill_font())
        return QSize(pill_width(metrics, self.value), max(24, metrics.height() + 8))

    def paintEvent(self, _event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setFont(self.pill_font())
            hint = self.sizeHint()
            rect = QRect(0, (self.height() - hint.height()) // 2, hint.width(), hint.height())
            paint_pill(painter, rect, self.value, self.color)


def badge(text, color):
    return Badge(text, color)


def paint_pill(painter, rect, text, color, background=None):
    """Paint the same status pill as badge() inside a delegate. rect is the full pill area."""
    metrics = QFontMetrics(painter.font())
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(tinted(color, background)))
    radius = rect.height() / 2
    painter.drawRoundedRect(QRectF(rect), radius, radius)
    painter.setBrush(QColor(dot_color(color)))
    painter.drawEllipse(QRectF(rect.left() + 10, rect.center().y() - 2.5, 6, 6))
    painter.setPen(QColor(readable_color(color)))
    text_rect = rect.adjusted(21, 0, -9, 0)
    painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter,
                     metrics.elidedText(text, Qt.TextElideMode.ElideRight, text_rect.width()))


@lru_cache(maxsize=72)
def round_photo(data, size):
    if not data:
        return QPixmap()
    source = QPixmap()
    if not source.loadFromData(data):
        return QPixmap()
    result = QPixmap(size * 2, size * 2)
    result.fill(Qt.GlobalColor.transparent)
    with QPainter(result) as painter:
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addEllipse(QRectF(result.rect()))
        painter.setClipPath(clip)
        painter.drawPixmap(QRect(0, 0, size * 2, size * 2), source)
    result.setDevicePixelRatio(2)
    return result


def avatar(name, size, color=CLIENT_COLORS[0], *, photo=None):
    image = round_photo(photo, size)
    initials = "".join(part[0] for part in name.split()[:2]).upper() or "?"
    widget = label(initials if image.isNull() else "")
    widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
    widget.setFixedSize(size, size)
    if not image.isNull():
        widget.setPixmap(image)
        widget.setAccessibleName(f"Avatar for {name}" if name else "Client avatar")
        return widget
    widget.setStyleSheet(
        f"QLabel {{ background: {tinted(color, weight=0.22 if is_dark() else 0.14)}; color: {readable_color(color)}; "
        f"border-radius: {size // 2}px; font-size: {round(size * .34)}px; font-weight: 700; }}"
    )
    return widget


def status_color(value):
    return {"Active": "#16A34A", "Inactive": "#64748B", "Archived": "#A15C07",
            "Enabled": "#16A34A", "Disabled": "#64748B"}.get(value, "#6941C6")


def display_date(value):
    if not value:
        return "—"
    try:
        if len(value) > 10:
            return datetime.fromisoformat(value).replace(tzinfo=timezone.utc).astimezone().strftime("%d %b %Y")
        return date.fromisoformat(value[:10]).strftime("%d %b %Y")
    except ValueError:
        return value


def file_size(value):
    if value < 1024:
        return f"{value:,} B"
    if value < 1024 ** 2:
        return f"{value / 1024:,.1f} KB"
    return f"{value / 1024 ** 2:,.1f} MB"


def ask(parent, title, text):
    return QMessageBox.question(
        parent, title, text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        QMessageBox.StandardButton.Cancel,
    ) == QMessageBox.StandardButton.Yes


def warning(parent, error, title="AccountPro"):
    QMessageBox.warning(parent, title, str(error))


def open_file(parent, path):
    if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).resolve()))):
        warning(parent, "Windows could not find an application to open this file or folder.")


def open_link(parent, url):
    try:
        url = web_url(url)
        if url and not QDesktopServices.openUrl(QUrl(url)):
            raise ValueError("Windows could not open this link.")
    except ValueError as error:
        warning(parent, error)


def menu_action(menu, text, icon_name, callback, enabled=True):
    action = menu.addAction(icon(icon_name), text)
    action.setEnabled(enabled)
    action.triggered.connect(lambda: callback())
    return action


def popup_button(parent, text=""):
    widget = button(text, "ellipsis" if not text else None, "compact", tooltip="More actions")
    menu = QMenu(widget)
    widget.setMenu(menu)
    return widget, menu


class ElidedLabel(QLabel):
    def __init__(self, text="", role=None):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        if role:
            self.setProperty("role", role)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.full_text = ""
        self.set_value(text)

    def set_value(self, text):
        self.full_text = str(text)
        self.setToolTip(self.full_text)
        self.render_text()

    def render_text(self):
        self.setText(self.fontMetrics().elidedText(
            self.full_text, Qt.TextElideMode.ElideRight, max(0, self.contentsRect().width()),
        ))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.render_text()
