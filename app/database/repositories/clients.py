from dataclasses import asdict, fields

from app.models.records import ClientInput

CLIENT_FIELDS = tuple(field.name for field in fields(ClientInput))


def save(connection, client, client_id=None):
    data = asdict(client)
    if client_id is None:
        row = connection.execute(
            f"INSERT INTO clients ({', '.join(CLIENT_FIELDS)}, created_at, updated_at, credential_id) "
            f"VALUES ({', '.join(':' + name for name in CLIENT_FIELDS)}, "
            "datetime('now'), datetime('now'), lower(hex(randomblob(16))))",
            data,
        )
        return row.lastrowid
    data["id"] = client_id
    connection.execute(
        f"UPDATE clients SET {', '.join(name + '=:' + name for name in CLIENT_FIELDS)}, "
        "updated_at=datetime('now') WHERE id=:id", data,
    )
    return client_id


def search(connection, query="", country="", archived=False, limit=12, offset=0):
    terms = [f"archived_at IS {'NOT ' if archived else ''}NULL"]
    args = []
    if query:
        terms.append("(" + " OR ".join(
            f"instr(casefold({column}), ?) > 0" for column in ("full_name", "email", "phone", "country", "location")
        ) + " OR instr(replace(replace(replace(replace(replace(phone, ' ', ''), '-', ''), '(', ''), ')', ''), '+', ''), ?) > 0)")
        digits = "".join(char for char in query if char.isdigit())
        phone_query = digits if all(char.isdigit() or char in "+ -()" for char in query) and digits else query
        args.extend([query.casefold()] * 5 + [phone_query])
    if country:
        terms.append("casefold(country)=?")
        args.append(country.casefold())
    condition = " AND ".join(terms)
    total = connection.execute(f"SELECT COUNT(*) FROM clients WHERE {condition}", args).fetchone()[0]
    rows = connection.execute(
        f"SELECT * FROM clients WHERE {condition} ORDER BY casefold(full_name), id LIMIT ? OFFSET ?",
        [*args, limit, offset],
    ).fetchall()
    return rows, total


def duplicates(connection, client, exclude=None):
    return connection.execute(
        "SELECT id, full_name FROM clients WHERE id <> ? AND "
        "((? <> '' AND casefold(email) = ?) OR (casefold(full_name) = ? AND casefold(country) = ?))",
        (exclude or 0, client.email, client.email.casefold(), client.full_name.casefold(), client.country.casefold()),
    ).fetchall()
