import hashlib
import hmac
import secrets

from app.utils.validation import ValidationError

DEFAULT_MINUTES = 5
LOCK_DELAYS = (1, 2, 5, 10, 15, 30, 60)
PIN_SETTING = "privacy_pin"
DELAY_SETTING = "privacy_lock_minutes"
PIN_ROUNDS = 300_000


def pin_hash(pin, salt):
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, PIN_ROUNDS).hex()


def matches_pin(pin, token):
    salt, separator, digest = token.partition(":")
    if not separator or len(salt) != 32 or len(digest) != 64:
        return False
    try:
        salt_bytes = bytes.fromhex(salt)
    except ValueError:
        return False
    return hmac.compare_digest(pin_hash(pin, salt_bytes), digest)


class ProtectionService:
    def __init__(self, catalog):
        self.catalog = catalog

    def preferences(self):
        token = self.catalog.setting(PIN_SETTING, "")
        delay = self.catalog.setting(DELAY_SETTING, str(DEFAULT_MINUTES))
        delays = {str(minutes): minutes for minutes in LOCK_DELAYS}
        return token, delays.get(delay, DEFAULT_MINUTES)

    def save(self, enabled, minutes, *, current_pin="", new_pin="", confirmation=""):
        token, _ = self.preferences()
        if token and not matches_pin(current_pin, token):
            raise ValidationError("Enter your current AccountPro PIN.")
        if minutes not in LOCK_DELAYS:
            raise ValidationError("Choose one of the available auto-lock delays.")
        if not enabled:
            token = ""
        elif new_pin or not token:
            if not 6 <= len(new_pin) <= 12 or not new_pin.isascii() or not new_pin.isdigit():
                raise ValidationError("Use 6 to 12 digits for your AccountPro PIN.")
            if new_pin != confirmation:
                raise ValidationError("The new PIN and confirmation must match.")
            salt = secrets.token_bytes(16)
            token = f"{salt.hex()}:{pin_hash(new_pin, salt)}"
        self.catalog.save_settings({PIN_SETTING: token, DELAY_SETTING: str(minutes)})
