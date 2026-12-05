from dataclasses import replace
from datetime import date

from app.database.repositories import history
from app.models.records import HistoryFilter
from app.utils.validation import ValidationError, web_url


class HistoryService:
    def __init__(self, database, attachments):
        self.database = database
        self.attachments = attachments

    def get(self, record_id):
        with self.database.connect() as connection:
            return connection.execute(history.HISTORY_SELECT + " WHERE h.id=?", (record_id,)).fetchone()

    def list(self, client_id, filters=None, sort=3, descending=True, limit=10, offset=0):
        with self.database.connect() as connection:
            return history.search(connection, client_id, filters or HistoryFilter(), sort, descending, limit, offset)

    def next_number(self, client_id, type_id):
        with self.database.connect() as connection:
            return history.next_number(connection, client_id, type_id)

    def save(self, client_id, data, record_id=None):
        with self.attachments.change() as change:
            return self.save_in(change, client_id, data, record_id)

    @staticmethod
    def save_in(change, client_id, data, record_id=None):
        try:
            test_date = date.fromisoformat(data.test_date).isoformat()
        except ValueError as error:
            raise ValidationError("Enter a valid test date.") from error
        data = replace(data, test_date=test_date, linkedin_url=web_url(data.linkedin_url),
                       notes=data.notes.strip(), title=data.title.strip())
        db = change.connection
        old = None
        if record_id is not None:
            old = db.execute(
                "SELECT test_type_id, status_id, attempt_number FROM work_history WHERE id=? AND client_id=?",
                (record_id, client_id),
            ).fetchone()
            if old is None:
                raise ValidationError("This record no longer exists.")
        for table, key in (("test_types", "test_type_id"), ("test_statuses", "status_id")):
            value = getattr(data, key)
            if old is None or old[key] != value:
                option = db.execute(
                    f"SELECT id FROM {table} WHERE id=? AND is_active=1 AND archived_at IS NULL", (value,),
                ).fetchone()
                if option is None:
                    raise ValidationError("Choose an enabled test type and status.")
        fields = (data.test_type_id, data.status_id, data.test_date, data.linkedin_url, data.notes, data.title)
        if old is None:
            client = db.execute("SELECT archived_at FROM clients WHERE id=?", (client_id,)).fetchone()
            if client is None or client[0]:
                raise ValidationError("Restore the client before adding test records.")
        attempt = old["attempt_number"] if old and old["test_type_id"] == data.test_type_id else (
            history.allocate_number(db, client_id, data.test_type_id)
        )
        if old is None:
            record_id = db.execute(
                "INSERT INTO work_history(test_type_id, status_id, test_date, linkedin_url, notes, title, "
                "client_id, attempt_number, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))", (*fields, client_id, attempt),
            ).lastrowid
        else:
            db.execute(
                "UPDATE work_history SET test_type_id=?, status_id=?, test_date=?, linkedin_url=?, notes=?, title=?, "
                "attempt_number=?, updated_at=datetime('now') WHERE id=?", (*fields, attempt, record_id),
            )
        if data.pdf:
            change.remove("work_history_id=? AND document_category='Test PDF'", (record_id,))
            change.add(client_id, data.pdf, "Test PDF", record_id)
        for source in data.attachments:
            change.add(client_id, source, "Test attachment", record_id)
        return record_id

    def delete(self, record_id):
        with self.attachments.change() as change:
            change.remove("work_history_id=?", (record_id,))
            change.connection.execute("DELETE FROM work_history WHERE id=?", (record_id,))
