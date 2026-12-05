from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import QFileDialog, QWidget

from app.config import RESOURCES
from app.ui.widgets.common import button, hbox, icon, label, warning
from app.utils.validation import ValidationError

SITES = {
    "da": "dataannotation", "dataannotation": "dataannotation", "handshake": "handshake",
    "afterquery": "afterquery", "outlier": "outlier", "mercor": "mercor",
}
ICON_SIZE = 64


@lru_cache(maxsize=128)
def site_icon(name, custom_png=None):
    if custom_png:
        image = QImage.fromData(custom_png)
    else:
        key = "".join(char for char in name.casefold() if char.isalnum())
        site = SITES.get(key)
        image = QImage(str(RESOURCES / "test-types" / f"{site}.png")) if site else QImage()
    if image.isNull():
        return icon("globe-2")
    result = QPixmap(ICON_SIZE, ICON_SIZE)
    result.fill(Qt.GlobalColor.transparent)
    with QPainter(result) as painter:
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawRoundedRect(QRectF(result.rect()), 14, 14)
        image = image.scaled(48, 48, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        painter.drawImage(QPoint((ICON_SIZE - image.width()) // 2, (ICON_SIZE - image.height()) // 2), image)
    return QIcon(result)


def read_icon(path):
    if Path(path).stat().st_size > 2_000_000:
        raise ValidationError("Choose an icon file smaller than 2 MB.")
    reader = QImageReader(str(path))
    reader.setDecideFormatFromContent(True)
    if bytes(reader.format()) not in {b"png", b"svg", b"ico", b"webp", b"jpeg"}:
        raise ValidationError("Choose an ICO, SVG, PNG, WebP, or JPEG image.")
    size = reader.size()
    if not size.isValid() or size.isEmpty() or size.width() * size.height() > 4_000_000:
        raise ValidationError("Choose a readable icon under 4 megapixels.")
    if max(size.width(), size.height()) > ICON_SIZE:
        reader.setScaledSize(size.scaled(QSize(ICON_SIZE, ICON_SIZE), Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        raise ValidationError("AccountPro could not read that icon.")
    result = QByteArray()
    buffer = QBuffer(result)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise ValidationError("AccountPro could not save that icon.")
    buffer.close()
    return bytes(result)


class TestTypeIconEditor(QWidget):
    def __init__(self, name, custom_png=None):
        super().__init__()
        self.name = name
        self.custom_png = custom_png
        self.changes = None
        row = hbox(8)
        self.setLayout(row)
        self.preview = label()
        self.preview.setFixedSize(28, 28)
        row.addWidget(self.preview)
        row.addWidget(button("Choose Icon", "file-up", callback=self.choose))
        self.reset = button("Reset Icon", "x", callback=lambda: self.set_icon(b""))
        row.addWidget(self.reset)
        row.addStretch()
        name.textChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.preview.setPixmap(site_icon(self.name.text().strip(), self.custom_png).pixmap(28, 28))
        self.reset.setEnabled(bool(self.custom_png))

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose Site Icon", "", "Icons (*.ico *.svg *.png *.webp *.jpg *.jpeg)")
        if path:
            try:
                self.set_icon(read_icon(path))
            except (ValueError, OSError) as error:
                warning(self, error)

    def set_icon(self, data):
        self.changes = data
        self.custom_png = data or None
        self.refresh()
