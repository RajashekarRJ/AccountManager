INITIAL_SCHEMA = """
CREATE TABLE clients (
    id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, country TEXT NOT NULL,
    gender TEXT NOT NULL DEFAULT '', age INTEGER CHECK(age BETWEEN 0 AND 130),
    email TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '', linkedin_url TEXT NOT NULL DEFAULT '',
    anydesk_id TEXT NOT NULL DEFAULT '', remote_support_reference TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK(status IN ('Active', 'Inactive')) DEFAULT 'Active',
    notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL, archived_at TEXT
);
CREATE TABLE test_types (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    description TEXT NOT NULL DEFAULT '', color TEXT NOT NULL,
    display_order INTEGER NOT NULL DEFAULT 0, is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, archived_at TEXT
);
CREATE TABLE test_statuses (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, color TEXT NOT NULL,
    result_category TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    archived_at TEXT
);
CREATE TABLE work_history (
    id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id),
    test_type_id INTEGER NOT NULL REFERENCES test_types(id),
    status_id INTEGER NOT NULL REFERENCES test_statuses(id),
    attempt_number INTEGER NOT NULL CHECK(attempt_number > 0), test_date TEXT NOT NULL,
    score REAL, linkedin_url TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    UNIQUE(client_id, test_type_id, attempt_number), UNIQUE(id, client_id)
);
CREATE TABLE attachments (
    id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id),
    work_history_id INTEGER, original_filename TEXT NOT NULL, stored_filename TEXT NOT NULL UNIQUE,
    relative_path TEXT NOT NULL UNIQUE, file_type TEXT NOT NULL,
    file_size INTEGER NOT NULL CHECK(file_size >= 0), document_category TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(work_history_id, client_id) REFERENCES work_history(id, client_id)
);
CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE attempt_counters (
    client_id INTEGER NOT NULL REFERENCES clients(id),
    test_type_id INTEGER NOT NULL REFERENCES test_types(id),
    last_attempt_number INTEGER NOT NULL CHECK(last_attempt_number > 0),
    PRIMARY KEY(client_id, test_type_id)
);
CREATE INDEX clients_name ON clients(full_name COLLATE NOCASE);
CREATE INDEX clients_country ON clients(country COLLATE NOCASE);
CREATE INDEX clients_email ON clients(email COLLATE NOCASE) WHERE email <> '';
CREATE INDEX history_client_date ON work_history(client_id, test_date DESC, id DESC);
CREATE INDEX history_type ON work_history(test_type_id);
CREATE INDEX history_status ON work_history(status_id);
CREATE INDEX attachments_client ON attachments(client_id);
CREATE INDEX attachments_history ON attachments(work_history_id);
CREATE UNIQUE INDEX attachments_resume ON attachments(client_id) WHERE document_category = 'Resume';
"""

TEST_TYPES = [
    ("DA", "#6941C6"), ("Handshake", "#175CD3"), ("AfterQuery", "#B54708"),
    ("Outlier", "#087E75"), ("Mercor", "#BE185D"),
]
TEST_STATUSES = [
    ("Pending", "#A15C07", "Open"), ("In Progress", "#175CD3", "Open"),
    ("Completed", "#087E75", "Completed"), ("Passed", "#15803D", "Positive"),
    ("Failed", "#B91C1C", "Negative"), ("Rejected", "#9F1239", "Negative"),
]
