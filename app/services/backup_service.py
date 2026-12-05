from contextlib import closing
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from app.config import Paths
from app.database.migrations import LATEST_VERSION
from app.utils.validation import ValidationError

DATABASE_ENTRY = "database/accountpro.db"
MANIFEST_ENTRY = "accountpro-format.txt"
FORMAT = b"AccountPro backup 1\n"
RESTORE_JOURNAL = ".restore-original"


def recover_interrupted_restore(paths):
    original = paths.root / RESTORE_JOURNAL
    if not original.is_dir():
        return
    for name in ("database", "attachments"):
        previous = original / name
        if previous.exists():
            current = paths.root / name
            if current.exists():
                shutil.rmtree(current)
            previous.rename(current)
    original.rmdir()


def attachment_entries(connection):
    return connection.execute("SELECT relative_path, file_size FROM attachments").fetchall()


class BackupService:
    def __init__(self, database):
        self.database = database
        self.paths = database.paths

    def create(self, destination):
        destination = Path(destination).resolve()
        for name in ("database", "attachments", "config", "logs", RESTORE_JOURNAL):
            if destination.is_relative_to((self.paths.root / name).resolve()):
                raise ValidationError("Save backups outside the managed database, attachment, configuration, and log folders.")
        with TemporaryDirectory(prefix=".accountpro-backup-", dir=destination.parent) as work:
            work = Path(work)
            snapshot = work / "snapshot.db"
            archive = work / "backup.zip"
            with self.database.lock:
                with closing(sqlite3.connect(self.paths.database)) as source, closing(sqlite3.connect(snapshot)) as copy:
                    source.backup(copy)
                    entries = attachment_entries(copy)
                with ZipFile(archive, "w", compression=ZIP_DEFLATED) as output:
                    output.writestr(MANIFEST_ENTRY, FORMAT)
                    output.write(snapshot, DATABASE_ENTRY)
                    for relative, size in entries:
                        path = self.paths.attachment_path(relative)
                        if not path.is_file() or path.stat().st_size != size:
                            raise ValidationError("A managed PDF is missing or has changed. The backup was not created.")
                        output.write(path, relative)
            archive.replace(destination)
        return destination

    def restore(self, source):
        with TemporaryDirectory(prefix=".accountpro-restore-", dir=self.paths.root) as work:
            stage = Paths(Path(work) / "data")
            stage.prepare()
            try:
                self.unpack(source, stage)
            except (BadZipFile, sqlite3.Error, KeyError, RuntimeError, NotImplementedError) as error:
                raise ValidationError("The selected file is not a readable AccountPro backup.") from error
            with self.database.lock:
                original = self.paths.root / RESTORE_JOURNAL
                original.mkdir()
                try:
                    for name in ("database", "attachments"):
                        live = self.paths.root / name
                        live.rename(original / name)
                        (stage.root / name).rename(live)
                    self.database.initialize()
                    original.rename(Path(work) / "previous")
                except BaseException:
                    recover_interrupted_restore(self.paths)
                    raise

    @staticmethod
    def unpack(source, stage):
        with ZipFile(source) as archive:
            names = archive.namelist()
            if len(set(names)) != len(names) or archive.getinfo(MANIFEST_ENTRY).file_size != len(FORMAT):
                raise ValidationError("The backup manifest is invalid.")
            if archive.read(MANIFEST_ENTRY) != FORMAT:
                raise ValidationError("This backup format is unsupported.")
            with archive.open(DATABASE_ENTRY) as contents, stage.database.open("wb") as target:
                shutil.copyfileobj(contents, target)
            with closing(sqlite3.connect(stage.database)) as connection:
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if not 1 <= version <= LATEST_VERSION:
                    raise ValidationError("This database version cannot be restored.")
                if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValidationError("The backup database is damaged.")
                if connection.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValidationError("The backup database contains invalid references.")
                required = {"clients", "test_types", "test_statuses", "work_history",
                            "attachments", "app_settings", "attempt_counters"}
                if version >= 2:
                    required.add("demo_clients")
                tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
                if not required <= tables:
                    raise ValidationError("The backup database is missing AccountPro tables.")
                entries = attachment_entries(connection)
            expected = {DATABASE_ENTRY, MANIFEST_ENTRY, *(relative for relative, _ in entries)}
            if set(names) != expected:
                raise ValidationError("The backup documents do not match the database.")
            for relative, size in entries:
                filename = PurePosixPath(relative)
                if filename.as_posix() != relative or len(filename.parts) != 3 or filename.parts[0] != "attachments":
                    raise ValidationError("The backup contains an invalid attachment path.")
                path = stage.attachment_path(relative)
                if archive.getinfo(relative).file_size != size:
                    raise ValidationError("A backup document has an invalid size.")
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(relative) as contents, path.open("xb") as target:
                    shutil.copyfileobj(contents, target)
