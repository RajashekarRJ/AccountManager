"""Design tokens for AccountPro.

Every color the UI uses comes from this module: the QSS template, the Qt palette,
and the custom-painted delegates. Change a value here and both themes stay in sync.
"""
import re

from PySide6.QtWidgets import QApplication

from app.config import RESOURCES

FONT_FAMILY = "Segoe UI"

LIGHT = {
    # Surfaces
    "canvas": "#F6F7F9",
    "surface": "#FFFFFF",
    "surface_alt": "#F9FAFB",
    "surface_hover": "#F2F4F7",
    "row_alt": "#FCFCFD",
    # Lines
    "border": "#E4E7EC",
    "border_strong": "#D0D5DD",
    "divider": "#EEF0F3",
    # Text
    "text": "#101828",
    "text_secondary": "#344054",
    "text_muted": "#667085",
    "text_disabled": "#98A2B3",
    # Brand accent
    "accent": "#5534E6",
    "accent_hover": "#4A2BD1",
    "accent_pressed": "#3F23B8",
    "accent_subtle": "#F4F1FF",
    "accent_subtle_hover": "#EBE5FF",
    "accent_border": "#D9CFFF",
    "accent_text": "#4A2BC9",
    "focus": "#8B6CFF",
    # Feedback
    "danger_text": "#B42318",
    "danger_bg": "#FEF3F2",
    "danger_border": "#FECDCA",
    "info_subtle": "#EFF6FF",
    "success_subtle": "#ECFDF3",
    # Sidebar (dark in both themes)
    "sidebar": "#111322",
    "sidebar_raised": "#191C2E",
    "sidebar_hover": "#1C1F33",
    "sidebar_active": "#272B45",
    "sidebar_border": "#252940",
    "sidebar_text": "#A4A9C0",
    "sidebar_text_active": "#FFFFFF",
    "sidebar_caption": "#6B7090",
    # Misc
    "scroll": "#D0D5DD",
    "scroll_hover": "#98A2B3",
    "tooltip": "#101828",
    "tooltip_text": "#FFFFFF",
    "icon": "#667085",
}

DARK = {
    "canvas": "#0E1016",
    "surface": "#161922",
    "surface_alt": "#1B1F2A",
    "surface_hover": "#212634",
    "row_alt": "#181B25",
    "border": "#272C39",
    "border_strong": "#363C4D",
    "divider": "#222734",
    "text": "#EDEFF5",
    "text_secondary": "#C4C9D6",
    "text_muted": "#8D94A7",
    "text_disabled": "#5E6578",
    "accent": "#6D4DF2",
    "accent_hover": "#7B5DF7",
    "accent_pressed": "#5D3FE0",
    "accent_subtle": "#221D3D",
    "accent_subtle_hover": "#2A2450",
    "accent_border": "#3B3270",
    "accent_text": "#B4A3FF",
    "focus": "#8B6CFF",
    "danger_text": "#FDA29B",
    "danger_bg": "#2D1A1D",
    "danger_border": "#55282C",
    "info_subtle": "#15213A",
    "success_subtle": "#13261E",
    "sidebar": "#0A0B11",
    "sidebar_raised": "#12141D",
    "sidebar_hover": "#161925",
    "sidebar_active": "#20233A",
    "sidebar_border": "#1B1E2A",
    "sidebar_text": "#9298AD",
    "sidebar_text_active": "#FFFFFF",
    "sidebar_caption": "#5C6278",
    "scroll": "#363C4D",
    "scroll_hover": "#5E6578",
    "tooltip": "#262B39",
    "tooltip_text": "#EDEFF5",
    "icon": "#8D94A7",
}


def is_dark():
    app = QApplication.instance()
    return bool(app and app.property("darkMode"))


def tokens(dark=None):
    return DARK if (is_dark() if dark is None else dark) else LIGHT


def color(name, dark=None):
    return tokens(dark)[name]


def stylesheet(dark):
    template = (RESOURCES / "styles" / "theme.qss").read_text(encoding="utf-8")
    values = tokens(dark)

    def substitute(match):
        key = match.group(1)
        if key == "icons":
            return (RESOURCES / "icons").as_posix()
        return values[key]

    return re.sub(r"@([a-z_]+)@", substitute, template)
