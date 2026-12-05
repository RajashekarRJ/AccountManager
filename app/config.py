from dataclasses import dataclass
import os
from pathlib import Path

APP_NAME = "AccountPro"
DEFAULT_HOTKEY = "Ctrl+Alt+F10"
RESOURCES = Path(__file__).resolve().parent.parent / "resources"
PAGE_SIZES = (10, 25, 50, 100)


@dataclass(frozen=True)
class Paths:
    root: Path

    @classmethod
    def local(cls):
        return cls(Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / APP_NAME)

    @property
    def database(self):
        return self.root / "database" / "accountpro.db"

    @property
    def attachments(self):
        return self.root / "attachments"

    @property
    def backups(self):
        return self.root / "backups"

    def prepare(self):
        folders = ("database", "attachments/resumes", "attachments/tests",
                   "attachments/documents", "backups", "logs", "config")
        for name in folders:
            (self.root / name).mkdir(parents=True, exist_ok=True)

    def attachment_path(self, relative_path):
        path = (self.root / relative_path).resolve()
        if not path.is_relative_to(self.attachments.resolve()):
            raise ValueError("Invalid attachment path.")
        return path
