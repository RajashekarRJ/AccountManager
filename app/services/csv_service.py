import csv
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.database.repositories import clients
from app.database.repositories.history import HISTORY_SELECT
from app.models.records import ClientInput
from app.services.client_service import validate_client
from app.utils.validation import ValidationError

CLIENT_COLUMNS = (*clients.CLIENT_FIELDS, "created_at", "updated_at", "archived_at")
HISTORY_COLUMNS = ("id", "client_id", "client_name", "test_type", "attempt_number", "test_date",
                   "status", "pdf", "linkedin_url", "notes", "created_at", "updated_at", "title")


class CsvService:
    def __init__(self, database):
        self.database = database

    def import_clients(self, path):
        added = skipped = 0
        with Path(path).open(newline="", encoding="utf-8-sig") as stream, self.database.connect(write=True) as db:
            reader = csv.DictReader(stream, strict=True)
            headers = {name.strip().casefold(): name for name in (reader.fieldnames or ())}
            if not {"full_name", "country"} <= headers.keys():
                raise ValidationError("The CSV needs full_name and country column headers.")
            for row in reader:
                if not any(row.values()):
                    continue
                data = {name: (row.get(headers.get(name)) or "") for name in clients.CLIENT_FIELDS}
                try:
                    data["age"] = int(data["age"]) if data["age"].strip() else None
                    data["status"] = data["status"] or "Active"
                    client = validate_client(ClientInput(**data))
                except ValueError as error:
                    raise ValidationError(f"CSV line {reader.line_num}. {error}") from error
                if clients.duplicates(db, client):
                    skipped += 1
                    continue
                client_id = clients.save(db, client)
                for name in ("created_at", "updated_at", "archived_at"):
                    value = row.get(headers.get(name))
                    if value:
                        valid = db.execute("SELECT datetime(?)", (value,)).fetchone()[0]
                        if not valid:
                            raise ValidationError(f"CSV line {reader.line_num} has an invalid {name} timestamp.")
                        db.execute(f"UPDATE clients SET {name}=? WHERE id=?", (valid, client_id))
                added += 1
        return added, skipped

    def export_clients(self, path):
        return self.export(path, CLIENT_COLUMNS, "SELECT * FROM clients ORDER BY casefold(full_name), id")

    def export_history(self, path):
        query = (
            "SELECT h.*, c.full_name AS client_name, COALESCE(a.display_name, a.original_filename) AS pdf "
            f"FROM ({HISTORY_SELECT}) h JOIN clients c ON c.id=h.client_id "
            "LEFT JOIN attachments a ON a.id=h.pdf_id ORDER BY test_date DESC, h.id DESC"
        )
        return self.export(path, HISTORY_COLUMNS, query)

    def export(self, path, columns, query):
        path = Path(path).resolve()
        for name in ("database", "attachments", "config", "logs"):
            if path.is_relative_to((self.database.paths.root / name).resolve()):
                raise ValidationError("Save CSV exports outside the managed data folders.")
        temporary = None
        try:
            with self.database.connect() as db, NamedTemporaryFile(
                mode="w", newline="", encoding="utf-8-sig", dir=path.parent, delete=False,
            ) as stream:
                temporary = stream.name
                writer = csv.writer(stream)
                writer.writerow(columns)
                count = 0
                for row in db.execute(query):
                    writer.writerow(row[name] for name in columns)
                    count += 1
            os.replace(temporary, path)
            return count
        finally:
            if temporary:
                Path(temporary).unlink(missing_ok=True)
