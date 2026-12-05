import re
from urllib.parse import urlsplit


class ValidationError(ValueError):
    pass


def web_url(value):
    value = value.strip()
    if not value:
        return ""
    try:
        parsed = urlsplit(value)
        if parsed.scheme in ("https", "http") and parsed.hostname and not parsed.username and not parsed.password:
            if not any(char.isspace() or char == "\\" for char in value):
                return value
    except ValueError:
        pass
    raise ValidationError("Enter a valid http:// or https:// URL.")


def tag_color(color):
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValidationError("Enter a color in #RRGGBB format.")
    return color.upper()
