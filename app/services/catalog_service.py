import sqlite3

from app.utils.validation import ValidationError, tag_color

RESULT_CATEGORIES = ("Open", "Completed", "Positive", "Negative")


class CatalogService:
    def __init__(self, database):
        self.database = database

    @staticmethod
    def table(kind):
        return {"type": "test_types", "status": "test_statuses"}[kind]

    def list(self, kind, active=False):
        table = self.table(kind)
        reference = "test_type_id" if kind == "type" else "status_id"
        order = "display_order, " if kind == "type" else ""
        condition = " WHERE is_active=1 AND archived_at IS NULL" if active else ""
        with self.database.connect() as connection:
            return connection.execute(
                f"SELECT c.*, (SELECT COUNT(*) FROM work_history WHERE {reference}=c.id) AS attempts "
                f"FROM {table} c{condition} ORDER BY {order}name COLLATE NOCASE",
            ).fetchall()

    def save(self, kind, name, color, *, item_id=None, description="", display_order=0,
             result_category="Open", active=True, icon_png=None):
        name = name.strip()
        if not name:
            raise ValidationError("A name is required.")
        color = tag_color(color)
        table = self.table(kind)
        data = {"name": name, "color": color, "is_active": int(active)}
        if kind == "type":
            data.update(description=description.strip(), display_order=int(display_order))
            if icon_png is not None:
                if icon_png and (len(icon_png) > 100_000 or not icon_png.startswith(b"\x89PNG\r\n\x1a\n")):
                    raise ValidationError("Choose a valid site icon.")
                data["icon_png"] = icon_png or None
        else:
            if result_category not in RESULT_CATEGORIES:
                raise ValidationError("Choose a result category.")
            data["result_category"] = result_category
        try:
            with self.database.connect(write=True) as connection:
                if item_id is None:
                    names = list(data)
                    values = [":" + key for key in names]
                    if kind == "type":
                        names.extend(["created_at", "updated_at"])
                        values.extend(["datetime('now')"] * 2)
                    return connection.execute(
                        f"INSERT INTO {table} ({', '.join(names)}) VALUES ({', '.join(values)})", data,
                    ).lastrowid
                assignments = [key + '=:' + key for key in data]
                if kind == "type":
                    assignments.append("updated_at=datetime('now')")
                connection.execute(
                    f"UPDATE {table} SET {', '.join(assignments)} WHERE id=:id", {**data, "id": item_id},
                )
                return item_id
        except sqlite3.IntegrityError as error:
            raise ValidationError("That name is already in use.") from error

    def archive(self, kind, item_id, archived=True):
        table = self.table(kind)
        stamp = "datetime('now')" if archived else "NULL"
        updated = ", updated_at=datetime('now')" if kind == "type" else ""
        with self.database.connect(write=True) as connection:
            connection.execute(f"UPDATE {table} SET archived_at={stamp}{updated} WHERE id=?", (item_id,))

    def setting(self, key, default):
        with self.database.connect() as connection:
            row = connection.execute("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
            return row[0] if row else default

    def save_settings(self, values):
        with self.database.connect(write=True) as connection:
            connection.executemany(
                "INSERT INTO app_settings(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", values.items(),
            )
