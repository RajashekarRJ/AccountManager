from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics
from PySide6.QtWidgets import QApplication, QAbstractItemView, QHeaderView, QStyle, QStyleOptionViewItem, QStyledItemDelegate, QTableView

from app.ui import theme
from app.ui.widgets.common import LINK_ICON, icon, paint_pill, pill_width

BADGE_ROLE = Qt.ItemDataRole.UserRole + 1
LINK_ROLE = Qt.ItemDataRole.UserRole + 2


class RowsModel(QAbstractTableModel):
    def __init__(self, headers, values, tags=None, links=None, *, icons=None, icon_only=()):
        super().__init__()
        self.headers = headers
        self.values = values
        self.tags = tags or {}
        self.links = links or {}
        self.icons = icons or {}
        self.icon_only = icon_only
        self.rows = []
        self.offset = 0

    def set_rows(self, rows, offset=0):
        self.beginResetModel()
        self.rows = rows
        self.offset = offset
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.headers[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        column = index.column()
        value = self.values[column](row, self.offset + index.row() + 1)
        if role == Qt.ItemDataRole.DisplayRole:
            return None if column in self.icon_only else value
        if role in (Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.AccessibleTextRole):
            return value
        if role == Qt.ItemDataRole.DecorationRole and column in self.icons:
            return self.icons[column](row)
        if role == BADGE_ROLE and column in self.tags:
            return self.tags[column](row)
        if role == LINK_ROLE and column in self.links:
            return self.links[column](row)
        return None


class AccentDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        color = index.data(BADGE_ROLE)
        image = index.data(LINK_ROLE)
        if not color and not image:
            super().paint(painter, option, index)
            return
        text = index.data()
        background = QStyleOptionViewItem(option)
        self.initStyleOption(background, index)
        background.text = ""
        widget = background.widget
        style = widget.style() if widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, background, painter, widget)
        painter.save()
        painter.setClipRect(option.rect)
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        area = option.rect.adjusted(9, 0, -5, 0)
        if color:
            font = QFont(option.font)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            metrics = QFontMetrics(font)
            height = max(24, metrics.height() + 8)
            rect = QRect(area.left(), area.center().y() - height // 2,
                         min(area.width(), pill_width(metrics, text)), height)
            paint_pill(painter, rect, text, color)
        else:
            x = area.left() if text else area.center().x() - 8
            tint = LINK_ICON if image != "ellipsis" else theme.color("icon")
            icon(image, tint).paint(painter, QRect(x, area.center().y() - 8, 16, 16))
            painter.setPen(QColor(theme.color("accent_text")))
            text_rect = area.adjusted(22, 0, 0, 0)
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter,
                             option.fontMetrics.elidedText(text, Qt.TextElideMode.ElideRight, text_rect.width()))
        painter.restore()

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QSize(size.width() + 8, max(40, size.height() + 16))


def configure_table(table, widths, stretch_last=False):
    table.setAlternatingRowColors(True)
    table.setItemDelegate(AccentDelegate(table))
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setWordWrap(False)
    table.setTextElideMode(Qt.TextElideMode.ElideRight)
    table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    table.setShowGrid(False)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(44)
    header = table.horizontalHeader()
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setMinimumSectionSize(40)
    header.setStretchLastSection(stretch_last)
    header.setMinimumHeight(39)
    for column, width in enumerate(widths):
        table.setColumnWidth(column, width)


class ActionTable(QTableView):
    def __init__(self):
        super().__init__()
        self.viewport().setMouseTracking(True)

    def mouseMoveEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        self.viewport().setCursor(
            Qt.CursorShape.PointingHandCursor if index.data(LINK_ROLE) else Qt.CursorShape.ArrowCursor
        )
        super().mouseMoveEvent(event)
