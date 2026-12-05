from dataclasses import fields, replace
import logging
import re

from app.database.repositories import clients
from app.services.credential_store import CredentialStore
from app.utils.validation import ValidationError, web_url

logger = logging.getLogger(__name__)


class DuplicateClient(ValidationError):
    pass


def validate_client(data):
    values = {field.name: getattr(data, field.name).strip() for field in fields(data) if field.name != "age"}
    data = replace(data, **values)
    if not data.full_name or not data.country:
        raise ValidationError("Full name and country are required.")
    if data.age is not None and (not isinstance(data.age, int) or not 0 <= data.age <= 130):
        raise ValidationError("Age must be a whole number from 0 to 130.")
    if data.email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", data.email):
        raise ValidationError("Enter a valid email address.")
    if data.status not in ("Active", "Inactive"):
        raise ValidationError("Choose an active or inactive client status.")
    return replace(data, linkedin_url=web_url(data.linkedin_url))


class ClientService:
    def __init__(self, database, attachments):
        self.database = database
        self.attachments = attachments
        self.credentials = CredentialStore()

    def save(self, data, client_id=None, resume=None, allow_duplicates=False, *, avatar=None):
        data = validate_client(data)
        if avatar and (len(avatar) > 200_000 or not avatar.startswith(b"\x89PNG\r\n\x1a\n")):
            raise ValidationError("Choose a valid avatar image.")
        with self.attachments.change() as change:
            duplicates = clients.duplicates(change.connection, data, client_id)
            if duplicates and not allow_duplicates:
                names = ", ".join(dict.fromkeys(row["full_name"] for row in duplicates))
                raise DuplicateClient(f"A client with this name and country or email already exists ({names}).")
            client_id = clients.save(change.connection, data, client_id)
            if avatar is not None:
                change.connection.execute("UPDATE clients SET avatar_png=? WHERE id=?", (avatar or None, client_id))
            if resume:
                change.add(client_id, resume, "Resume")
            return client_id

    def credential_key(self, client_id):
        with self.database.connect() as connection:
            row = connection.execute("SELECT credential_id FROM clients WHERE id=?", (client_id,)).fetchone()
        if not row:
            raise ValidationError("This client no longer exists.")
        return row[0]

    def support_password(self, client_id):
        with self.database.lock:
            return self.credentials.read(self.credential_key(client_id))

    def has_support_password(self, client_id):
        with self.database.lock:
            return self.credentials.contains(self.credential_key(client_id))

    def set_support_password(self, client_id, password):
        with self.database.lock:
            self.credentials.write(self.credential_key(client_id), password)

    def remove_support_password(self, client_id):
        with self.database.lock:
            self.credentials.delete(self.credential_key(client_id))

    def get(self, client_id):
        with self.database.connect() as connection:
            return connection.execute("SELECT * FROM clients WHERE id=?", (client_id,)).fetchone()

    def search(self, query="", country="", archived=False, limit=12, offset=0):
        with self.database.connect() as connection:
            return clients.search(connection, query.strip(), country, archived, limit, offset)

    def countries(self, archived=False):
        with self.database.connect() as connection:
            return [row[0] for row in connection.execute(
                "SELECT MIN(country) FROM clients WHERE (archived_at IS NOT NULL)=? "
                "GROUP BY casefold(country) ORDER BY casefold(country)", (archived,),
            )]

    def position(self, client_id, archived=False):
        with self.database.connect() as connection:
            return connection.execute(
                "SELECT COUNT(*) FROM clients c JOIN clients target ON target.id=? "
                "WHERE (c.archived_at IS NOT NULL)=? AND "
                "(casefold(c.full_name), c.id) < (casefold(target.full_name), target.id)",
                (client_id, archived),
            ).fetchone()[0]

    def archive(self, client_id, archived=True):
        value = "datetime('now')" if archived else "NULL"
        with self.database.connect(write=True) as connection:
            connection.execute(
                f"UPDATE clients SET archived_at={value}, updated_at=datetime('now') WHERE id=?", (client_id,),
            )

    def delete(self, client_id):
        with self.database.lock:
            with self.attachments.change() as change:
                key = self.delete_in(change, client_id)
            self.remove_deleted_credentials([key])

    @staticmethod
    def delete_in(change, client_id):
        key = change.connection.execute("SELECT credential_id FROM clients WHERE id=?", (client_id,)).fetchone()
        change.remove("client_id=?", (client_id,))
        for table in ("work_history", "attempt_counters", "demo_clients"):
            change.connection.execute(f"DELETE FROM {table} WHERE client_id=?", (client_id,))
        change.connection.execute("DELETE FROM clients WHERE id=?", (client_id,))
        return key[0] if key else None

    def remove_deleted_credentials(self, keys):
        for key in keys:
            if key:
                try:
                    self.credentials.delete(key)
                except OSError:
                    logger.exception("Could not remove the deleted client's credential.")

    def summary(self, client_id):
        with self.database.connect() as connection:
            return connection.execute(
                "SELECT COUNT(h.id) AS total, MAX(h.test_date) AS last_activity, "
                "CASE WHEN c.archived_at IS NULL THEN c.status ELSE 'Archived' END AS status "
                "FROM clients c LEFT JOIN work_history h ON h.client_id=c.id WHERE c.id=? GROUP BY c.id",
                (client_id,),
            ).fetchone()
