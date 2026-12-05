from contextlib import contextmanager
import logging
from pathlib import Path
import shutil
from uuid import uuid4

from pypdf import PdfReader

from app.utils.validation import ValidationError

CATEGORIES = {"Resume": "resumes", "Test PDF": "tests", "Test attachment": "tests", "Document": "documents"}
logger = logging.getLogger(__name__)


def validate_pdf(path):
    try:
        if path.suffix.lower() != ".pdf":
            raise ValueError()
        with path.open("rb") as source:
            if source.read(5) != b"%PDF-":
                raise ValueError()
            source.seek(0)
            reader = PdfReader(source)
            if not reader.is_encrypted and len(reader.pages) == 0:
                raise ValueError()
    except Exception as error:
        raise ValidationError(f"{path.name} is missing or is not a readable PDF.") from error
    return path


def remove_file(path):
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Could not remove an unreferenced managed file.")


class AttachmentChange:
    def __init__(self, connection, paths):
        self.connection = connection
        self.paths = paths
        self.created = []
        self.removed = []

    def add(self, client_id, source, category, history_id=None):
        source = validate_pdf(Path(source))
        filename = uuid4().hex + ".pdf"
        relative = f"attachments/{CATEGORIES[category]}/{filename}"
        destination = self.paths.attachment_path(relative)
        with source.open("rb") as reader, destination.open("xb") as writer:
            self.created.append(destination)
            shutil.copyfileobj(reader, writer)
        validate_pdf(destination)
        if category == "Resume":
            self.remove("client_id=? AND document_category='Resume'", (client_id,))
        return self.connection.execute(
            "INSERT INTO attachments(client_id, work_history_id, original_filename, stored_filename, "
            "relative_path, file_type, file_size, document_category, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'application/pdf', ?, ?, datetime('now'))",
            (client_id, history_id, source.name, filename, relative, destination.stat().st_size, category),
        ).lastrowid

    def remove(self, condition, args):
        rows = self.connection.execute(f"SELECT relative_path FROM attachments WHERE {condition}", args)
        self.removed.extend(self.paths.attachment_path(row[0]) for row in rows)
        self.connection.execute(f"DELETE FROM attachments WHERE {condition}", args)


class AttachmentService:
    def __init__(self, database):
        self.database = database

    @contextmanager
    def change(self):
        with self.database.lock:
            change = None
            try:
                with self.database.connect(write=True) as connection:
                    change = AttachmentChange(connection, self.database.paths)
                    yield change
            except BaseException:
                if change:
                    for path in change.created:
                        remove_file(path)
                raise
            for path in change.removed:
                remove_file(path)

    def add(self, client_id, source, category="Document", history_id=None):
        with self.change() as change:
            return change.add(client_id, source, category, history_id)

    def list(self, client_id, history_id=None):
        sql = "SELECT *, COALESCE(display_name, original_filename) AS filename FROM attachments WHERE client_id=?"
        args = [client_id]
        if history_id is not None:
            sql += " AND work_history_id=?"
            args.append(history_id)
        with self.database.connect() as connection:
            return connection.execute(
                sql + " ORDER BY document_category <> 'Resume', created_at DESC, id DESC", args,
            ).fetchall()

    def open_path(self, attachment_id):
        with self.database.connect() as connection:
            row = connection.execute("SELECT relative_path FROM attachments WHERE id=?", (attachment_id,)).fetchone()
            if not row:
                raise ValidationError("This attachment has been removed.")
            path = self.database.paths.attachment_path(row[0])
            if not path.is_file():
                raise ValidationError("The PDF is missing from the local data folder.")
            try:
                return validate_pdf(path)
            except ValidationError as error:
                raise ValidationError("The managed PDF is damaged or unreadable.") from error

    def rename(self, attachment_id, name):
        name = name.strip()
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        if len(name) <= 4 or len(name) > 240 or any(char in '<>:/\\|?*"' or ord(char) < 32 for char in name):
            raise ValidationError("Enter a valid PDF filename.")
        with self.database.connect(write=True) as connection:
            connection.execute("UPDATE attachments SET display_name=? WHERE id=?", (name, attachment_id))

    def remove(self, attachment_id):
        with self.change() as change:
            change.remove("id=?", (attachment_id,))
