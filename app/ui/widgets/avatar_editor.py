from PySide6.QtCore import QByteArray, QBuffer, QIODevice, Qt
from PySide6.QtGui import QImageReader
from PySide6.QtWidgets import QFileDialog, QWidget

from app.ui.widgets.common import avatar, button, hbox, warning
from app.utils.validation import ValidationError

AVATAR_SIZE = 192


def read_avatar(path):
    reader = QImageReader(str(path))
    reader.setDecideFormatFromContent(True)
    reader.setAutoTransform(True)
    if bytes(reader.format()).lower() not in {b"png", b"jpeg", b"jpg", b"webp", b"bmp"}:
        raise ValidationError("Choose a PNG, JPEG, WebP, or BMP image.")
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > 40_000_000:
        raise ValidationError("Choose a readable image under 40 megapixels.")
    image = reader.read()
    if image.isNull():
        raise ValidationError("AccountPro could not read this image.")
    side = min(image.width(), image.height())
    square = image.copy((image.width() - side) // 2, (image.height() - side) // 2, side, side)
    square = square.scaled(
        AVATAR_SIZE, AVATAR_SIZE, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation,
    )
    result = QByteArray()
    buffer = QBuffer(result)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not square.save(buffer, "PNG"):
        raise ValidationError("AccountPro could not save the avatar image.")
    buffer.close()
    return bytes(result)


class AvatarEditor(QWidget):
    def __init__(self, client=None):
        super().__init__()
        self.photo = client["avatar_png"] if client else None
        self.changes = None
        self.name = client["full_name"] if client else ""
        self.row = hbox(8)
        self.setLayout(self.row)
        self.row.addWidget(avatar(self.name, 38, photo=self.photo))
        self.row.addWidget(button("Choose Image", "user-round", callback=self.choose))
        self.remove_button = button("Remove", "x", callback=self.remove)
        self.remove_button.setEnabled(bool(self.photo))
        self.row.addWidget(self.remove_button)
        self.row.addStretch()

    def choose(self):
        source, _ = QFileDialog.getOpenFileName(self, "Choose Client Avatar", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if source:
            try:
                self.update_photo(read_avatar(source))
            except (ValueError, OSError) as error:
                warning(self, error)

    def remove(self):
        self.update_photo(b"")

    def update_photo(self, photo):
        self.changes = photo
        self.photo = photo
        previous = self.row.takeAt(0).widget()
        previous.hide()
        previous.deleteLater()
        self.row.insertWidget(0, avatar(self.name, 38, photo=photo))
        self.remove_button.setEnabled(bool(photo))
