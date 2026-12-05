HISTORY_SELECT = """
SELECT h.id, h.client_id, h.test_type_id, h.status_id, h.attempt_number,
       h.test_date, h.linkedin_url, h.notes, h.created_at, h.updated_at, h.title,
       t.name AS test_type, t.icon_png AS type_icon_png,
       s.name AS status, s.color AS status_color,
       (SELECT a.id FROM attachments a WHERE a.work_history_id=h.id
        AND a.document_category='Test PDF' ORDER BY a.id LIMIT 1) AS pdf_id
FROM work_history h
JOIN test_types t ON t.id=h.test_type_id
JOIN test_statuses s ON s.id=h.status_id
"""

SORT_COLUMNS = (
    "h.id", "casefold(t.name)", "h.attempt_number", "h.test_date", "casefold(s.name)",
    "pdf_id", "casefold(h.linkedin_url)", "casefold(h.notes)", "casefold(h.title)",
)


def next_number(connection, client_id, test_type_id):
    row = connection.execute(
        "SELECT last_attempt_number FROM attempt_counters WHERE client_id=? AND test_type_id=?",
        (client_id, test_type_id),
    ).fetchone()
    return 1 if row is None else row[0] + 1


def allocate_number(connection, client_id, test_type_id):
    return connection.execute(
        "INSERT INTO attempt_counters(client_id, test_type_id, last_attempt_number) VALUES (?, ?, 1) "
        "ON CONFLICT(client_id, test_type_id) DO UPDATE SET last_attempt_number=last_attempt_number+1 "
        "RETURNING last_attempt_number", (client_id, test_type_id),
    ).fetchone()[0]


def search(connection, client_id, filters, sort, descending, limit, offset):
    clauses = ["h.client_id=?"]
    args = [client_id]
    for field, operator, value in (
        ("h.test_type_id", "=", filters.test_type_id), ("h.status_id", "=", filters.status_id),
        ("h.test_date", ">=", filters.date_from), ("h.test_date", "<=", filters.date_to),
    ):
        if value:
            clauses.append(f"{field} {operator} ?")
            args.append(value)
    if filters.search.strip():
        fields = ("t.name", "h.title", "s.name", "h.attempt_number", "h.test_date", "h.notes", "h.linkedin_url")
        clauses.append("(" + " OR ".join(f"instr(casefold(CAST({field} AS TEXT)), ?) > 0" for field in fields) + ")")
        args.extend([filters.search.strip().casefold()] * len(fields))
    where = " WHERE " + " AND ".join(clauses)
    join = " FROM work_history h JOIN test_types t ON t.id=h.test_type_id JOIN test_statuses s ON s.id=h.status_id"
    total = connection.execute("SELECT COUNT(*)" + join + where, args).fetchone()[0]
    order = SORT_COLUMNS[sort] if 0 <= sort < len(SORT_COLUMNS) else SORT_COLUMNS[3]
    direction = "DESC" if descending else "ASC"
    rows = connection.execute(
        HISTORY_SELECT + where + f" ORDER BY {order} {direction}, h.id {direction} LIMIT ? OFFSET ?",
        [*args, limit, offset],
    ).fetchall()
    return rows, total
