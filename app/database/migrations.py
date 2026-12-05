from app.database.schema import INITIAL_SCHEMA, TEST_STATUSES, TEST_TYPES

LATEST_VERSION = 6


def initialize_schema(connection):
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version > LATEST_VERSION:
        raise ValueError("This database requires a newer version of AccountPro.")
    if version < 1:
        for statement in INITIAL_SCHEMA.split(";"):
            if statement.strip():
                connection.execute(statement)
        connection.executemany(
            "INSERT INTO test_types(name, color, display_order, created_at, updated_at) "
            "VALUES (?, ?, ?, datetime('now'), datetime('now'))",
            [(name, color, index * 10) for index, (name, color) in enumerate(TEST_TYPES, 1)],
        )
        connection.executemany(
            "INSERT INTO test_statuses(name, color, result_category) VALUES (?, ?, ?)", TEST_STATUSES,
        )
        connection.execute("PRAGMA user_version = 1")
    if version < 2:
        connection.execute(
            "CREATE TABLE demo_clients (client_id INTEGER PRIMARY KEY REFERENCES clients(id))"
        )
        connection.execute("PRAGMA user_version = 2")
    if version < 3:
        connection.execute("ALTER TABLE attachments ADD COLUMN display_name TEXT")
        connection.execute("PRAGMA user_version = 3")
    if version < 4:
        connection.execute("ALTER TABLE clients ADD COLUMN google_remote TEXT NOT NULL DEFAULT ''")
        connection.execute("ALTER TABLE clients ADD COLUMN avatar_png BLOB")
        connection.execute("ALTER TABLE clients ADD COLUMN credential_id TEXT NOT NULL DEFAULT ''")
        connection.execute("UPDATE clients SET credential_id=lower(hex(randomblob(16)))")
        connection.execute("CREATE UNIQUE INDEX clients_credential_id ON clients(credential_id)")
        connection.execute("PRAGMA user_version = 4")
    if version < 5:
        connection.execute("ALTER TABLE work_history ADD COLUMN title TEXT NOT NULL DEFAULT ''")
        connection.execute("PRAGMA user_version = 5")
    if version < 6:
        connection.execute("ALTER TABLE test_types ADD COLUMN icon_png BLOB")
        connection.execute("PRAGMA user_version = 6")
