from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import csv
from dataclasses import replace
import shutil
import sqlite3
from zipfile import ZipFile

import pytest

from app.database.migrations import LATEST_VERSION
from app.models.records import ClientInput, HistoryFilter, HistoryInput
from app.services.backup_service import DATABASE_ENTRY, FORMAT, MANIFEST_ENTRY, RESTORE_JOURNAL
from app.services.client_service import DuplicateClient
from app.services.context import Services
from app.utils.validation import ValidationError


def test_create_edit_validate_and_find_client(services, client):
    row = services.clients.get(client)
    assert row["full_name"] == "Zoë Fiction"
    assert row["created_at"] and row["age"] == 35
    for query in ("ZOË", "@example.com", "5555-0123", "Japan", "Tokyo", "81355550123"):
        rows, total = services.clients.search(query)
        assert total == 1 and rows[0]["id"] == client
    assert services.clients.search(country="JAPAN")[1] == 1
    assert services.clients.search(country="Canada")[1] == 0
    with pytest.raises(DuplicateClient):
        services.clients.save(ClientInput("A duplicate", "Canada", email="ZOE@example.com"))
    with pytest.raises(ValidationError, match="required"):
        services.clients.save(ClientInput())
    with pytest.raises(ValidationError, match="valid email"):
        services.clients.save(ClientInput("Another client", "Japan", email="invalid"))
    with pytest.raises(ValidationError, match="valid http"):
        services.clients.save(ClientInput("Another client", "Japan", linkedin_url="file:///c:/local"))
    services.clients.save(ClientInput("Zoë Fiction", "Canada", status="Inactive", notes="Edited"), client)
    updated = services.clients.get(client)
    assert updated["created_at"] == row["created_at"] and updated["country"] == "Canada"
    assert updated["notes"] == "Edited" and services.clients.summary(client)["status"] == "Inactive"


def test_archive_restore_and_explicit_client_delete(services, client, catalogs, pdf):
    types, statuses = catalogs
    record = services.history.save(client, HistoryInput(types["DA"], statuses["Passed"], "2026-11-24", pdf=pdf))
    services.clients.archive(client)
    assert services.clients.search()[1] == 0 and services.clients.search(archived=True)[1] == 1
    assert services.clients.summary(client)["status"] == "Archived"
    assert services.history.get(record)
    with pytest.raises(ValidationError, match="Restore"):
        services.history.save(client, HistoryInput(types["DA"], statuses["Passed"], "2026-11-24"))
    services.clients.archive(client, False)
    assert services.clients.search()[1] == 1
    with services.database.connect(write=True) as connection, pytest.raises(sqlite3.IntegrityError):
        connection.execute("DELETE FROM clients WHERE id=?", (client,))
    path = services.attachments.open_path(services.history.get(record)["pdf_id"])
    services.clients.delete(client)
    assert not path.exists() and services.history.get(record) is None and services.clients.get(client) is None


def test_dynamic_test_types_and_statuses(services, client):
    catalog = services.catalog
    kind = catalog.save("type", "Sample Type", "#123456", description="Initial", display_order=25)
    status = catalog.save("status", "Reviewed", "#455667", result_category="Completed")
    data = HistoryInput(kind, status, "2026-11-24")
    record = services.history.save(client, data)
    catalog.save("type", "Renamed Type", "#008811", item_id=kind, description="Updated", display_order=0)
    catalog.save("status", "Confirmed", "#112233", item_id=status, result_category="Positive")
    renamed = catalog.list("type")[0]
    assert (renamed["name"], renamed["description"], renamed["color"], renamed["attempts"]) == (
        "Renamed Type", "Updated", "#008811", 1,
    )
    with pytest.raises(ValidationError, match="already in use"):
        catalog.save("type", "renamed type", "#123456")
    catalog.archive("type", kind)
    catalog.archive("status", status)
    assert kind not in {row["id"] for row in catalog.list("type", active=True)}
    assert status not in {row["id"] for row in catalog.list("status", active=True)}
    with pytest.raises(ValidationError, match="enabled"):
        services.history.save(client, data)
    services.history.save(client, replace(data, notes="Historical edit"), record)
    assert services.history.get(record)["status"] == "Confirmed"
    assert services.history.get(record)["test_type"] == "Renamed Type"
    catalog.archive("type", kind, False)
    catalog.archive("status", status, False)
    assert services.history.next_number(client, kind) == 2
    catalog.save("type", "Renamed Type", "#123456", item_id=kind, active=False)
    assert kind not in {row["id"] for row in catalog.list("type", active=True)}


def test_more_than_25_attempts_and_no_reuse(services, client, catalogs):
    types, statuses = catalogs
    data = HistoryInput(types["DA"], statuses["Passed"], "2026-11-24")
    ids = [services.history.save(client, data) for _ in range(31)]
    rows, total = services.history.list(client, sort=2, descending=False, limit=100)
    assert total == 31
    assert [row["attempt_number"] for row in rows] == list(range(1, 32))
    services.history.delete(ids[-1])
    assert services.history.next_number(client, types["DA"]) == 32
    other_type = services.history.save(client, replace(data, test_type_id=types["Handshake"]))
    other_client = services.clients.save(ClientInput("New Person", "Norway"))
    first = services.history.save(other_client, data)
    assert services.history.get(first)["attempt_number"] == services.history.get(other_type)["attempt_number"] == 1
    next_id = services.history.save(client, data)
    assert services.history.get(next_id)["attempt_number"] == 32


def test_concurrent_attempt_generation(services, client, catalogs):
    types, statuses = catalogs
    data = HistoryInput(types["DA"], statuses["Pending"], "2026-11-24")
    databases = [Services(services.database.paths) for _ in range(4)]
    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(lambda n: databases[n % 4].history.save(client, data), range(28)))
    rows, total = services.history.list(client, sort=2, descending=False, limit=50)
    assert total == 28
    assert [row["attempt_number"] for row in rows] == list(range(1, 29))


def test_pdf_management_preserves_original_filename(services, client, pdf, tmp_path):
    first = services.attachments.add(client, pdf, "Resume")
    managed = services.attachments.open_path(first)
    assert managed != pdf and managed.read_bytes() == pdf.read_bytes()
    assert managed.is_relative_to(services.database.paths.attachments)
    services.attachments.rename(first, "Fresh resume")
    item = services.attachments.list(client)[0]
    assert item["filename"] == "Fresh resume.pdf" and item["original_filename"] == "example.pdf"
    invalid = tmp_path / "invalid.pdf"
    invalid.write_bytes(b"not a PDF")
    with pytest.raises(ValidationError, match="readable PDF"):
        services.attachments.add(client, invalid, "Resume")
    assert services.attachments.open_path(first) == managed
    second = services.attachments.add(client, pdf, "Resume")
    assert not managed.exists() and len(services.attachments.list(client)) == 1
    missing = services.attachments.open_path(second)
    missing.unlink()
    with pytest.raises(ValidationError, match="missing"):
        services.attachments.open_path(second)
    services.attachments.remove(second)
    assert not services.attachments.list(client)


def test_edit_history_and_manage_several_attachments(services, client, catalogs, pdf, tmp_path):
    types, statuses = catalogs
    data = HistoryInput(types["DA"], statuses["Pending"], "2026-11-24", pdf=pdf, attachments=[pdf, pdf])
    record = services.history.save(client, data)
    archived_files = services.attachments.list(client, record)
    assert len(archived_files) == 3 and len({row["stored_filename"] for row in archived_files}) == 3
    with services.database.connect(write=True) as db:
        db.execute("UPDATE work_history SET score=? WHERE id=?", (87.456, record))
    updated = replace(data, status_id=statuses["Passed"], notes="Client confirmed",
                      test_date="2026-11-22", pdf=None, attachments=[])
    assert services.history.save(client, updated, record) == record
    assert services.history.get(record)["attempt_number"] == 1
    assert services.history.get(record)["notes"] == "Client confirmed"
    assert "score" not in services.history.get(record).keys()
    assert services.history.list(client, HistoryFilter(search="87.456"))[1] == 0
    with services.database.connect() as db:
        assert db.execute("SELECT score FROM work_history WHERE id=?", (record,)).fetchone()[0] == 87.456
    assert services.clients.summary(client)["last_activity"] == "2026-11-22"
    assert len(services.attachments.list(client, record)) == 3
    services.history.save(client, replace(updated, test_type_id=types["Mercor"]), record)
    assert services.history.get(record)["test_type"] == "Mercor"
    assert services.history.next_number(client, types["DA"]) == 2
    assert services.history.next_number(client, types["Mercor"]) == 2
    broken = tmp_path / "corrupt.pdf"
    broken.write_bytes(b"%PDF-")
    with pytest.raises(ValidationError):
        services.history.save(client, replace(data, attachments=[broken]))
    assert services.history.next_number(client, types["DA"]) == 2
    assert services.clients.summary(client)["total"] == 1
    assert len(list(services.database.paths.attachments.rglob("*.pdf"))) == 3


def test_filter_sort_and_page_history(services, client, catalogs):
    types, statuses = catalogs
    for date, status, kind, title, note in (
        ("2026-11-24", "Passed", "DA", "Basics", "Alpha"),
        ("2026-11-23", "Passed", "DA", "Reporting", "alpha again"),
        ("2026-11-22", "Failed", "Handshake", "Intake", "Beta"),
        ("2026-11-21", "Failed", "DA", "Follow-up", "Alpha"),
    ):
        services.history.save(client, HistoryInput(types[kind], statuses[status], date, title=title, notes=note))
    filters = HistoryFilter(types["DA"], statuses["Passed"], "2026-11-23", "2026-11-24", "ALPHA")
    first, total = services.history.list(client, filters, sort=8, descending=False, limit=1)
    second, _ = services.history.list(client, filters, sort=8, descending=False, limit=1, offset=1)
    assert total == 2 and [first[0]["title"], second[0]["title"]] == ["Basics", "Reporting"]
    assert services.history.list(client, HistoryFilter(date_from="2026-11-25"))[1] == 0


def test_csv_import_export_and_persistence(services, client, catalogs, pdf, tmp_path):
    source = tmp_path / "source.csv"
    source.write_text("full_name,country,email,age,notes\n"
                      "Zoe copy,Japan,zoe@example.com,35,Skipped\n"
                      'Émile Fiction,France,emile@example.com,45,"Parsed, with comma"\n', encoding="utf-8-sig")
    assert services.csv.import_clients(source) == (1, 1)
    types, statuses = catalogs
    services.history.save(client, HistoryInput(
        types["Outlier"], statuses["Completed"], "2026-11-24", pdf=pdf, title="Data review",
    ))
    clients = tmp_path / "clients.csv"
    history = tmp_path / "history.csv"
    assert services.csv.export_clients(clients) == 2
    assert services.csv.export_history(history) == 1
    with history.open(encoding="utf-8-sig", newline="") as stream:
        row = next(csv.DictReader(stream))
    assert row["client_name"] == "Zoë Fiction" and row["pdf"] == "example.pdf"
    assert row["title"] == "Data review"
    assert "score" not in row
    other = Services(replace(services.database.paths, root=tmp_path / "Other"))
    assert other.csv.import_clients(clients) == (2, 0)
    assert other.clients.search("émile")[0][0]["notes"] == "Parsed, with comma"
    invalid = tmp_path / "invalid.csv"
    invalid.write_text("full_name,country,age\nValid,Japan,27\nInvalid,China,300\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="line 3"):
        services.csv.import_clients(invalid)
    reopened = Services(services.database.paths)
    assert reopened.clients.search()[1] == 2
    assert reopened.history.list(client)[1] == 1


def test_backup_restore_data_files_preferences_and_counters(services, client, catalogs, pdf, tmp_path):
    kinds, statuses = catalogs
    data = HistoryInput(kinds["DA"], statuses["Pending"], "2026-11-24", pdf=pdf)
    record = services.history.save(client, data)
    removed = services.history.save(client, replace(data, pdf=None))
    services.history.delete(removed)
    attachment = services.history.get(record)["pdf_id"]
    services.catalog.save_settings({"theme": "Dark", "page_size": "50"})
    backup = services.backups.create(tmp_path / "normal.zip")
    services.clients.delete(client)
    services.catalog.save_settings({"theme": "Light"})
    services.backups.restore(backup)
    assert services.clients.get(client)["full_name"] == "Zoë Fiction"
    assert services.attachments.open_path(attachment).read_bytes() == pdf.read_bytes()
    assert services.history.next_number(client, kinds["DA"]) == 3
    assert services.catalog.setting("theme", "Light") == "Dark"


def test_invalid_backup_leaves_live_data_untouched(services, client, tmp_path):
    bad = tmp_path / "bad.zip"
    with ZipFile(bad, "w") as archive:
        archive.writestr(MANIFEST_ENTRY, FORMAT)
        archive.write(services.database.paths.database, DATABASE_ENTRY)
        archive.writestr("../outside.pdf", b"extra")
    with pytest.raises(ValidationError, match="do not match"):
        services.backups.restore(bad)
    assert services.clients.get(client)
    assert not (tmp_path / "outside.pdf").exists()


def test_migration_preserves_existing_rows_and_restore_recovers_on_startup(services, client, catalogs):
    paths = services.database.paths
    types, statuses = catalogs
    record = services.history.save(client, HistoryInput(types["DA"], statuses["Passed"], "2026-11-24"))
    with services.database.connect(write=True) as connection:
        connection.execute("ALTER TABLE attachments DROP COLUMN display_name")
        connection.execute("ALTER TABLE work_history DROP COLUMN title")
        connection.execute("ALTER TABLE test_types DROP COLUMN icon_png")
        connection.execute("DROP INDEX clients_credential_id")
        for field in ("google_remote", "avatar_png", "credential_id"):
            connection.execute(f"ALTER TABLE clients DROP COLUMN {field}")
        connection.execute("PRAGMA user_version=2")
    journal = paths.root / RESTORE_JOURNAL
    journal.mkdir()
    original = journal / "database"
    paths.database.parent.rename(original)
    paths.database.parent.mkdir()
    shutil.copyfile(original / paths.database.name, paths.database)
    with closing(sqlite3.connect(paths.database)) as connection, connection:
        connection.execute("UPDATE clients SET full_name='Interrupted restore'")
    reopened = Services(paths)
    assert reopened.clients.get(client)["full_name"] == "Zoë Fiction"
    assert reopened.clients.get(client)["google_remote"] == "" and len(reopened.clients.credential_key(client)) == 32
    row = reopened.history.get(record)
    assert row["title"] == "" and row["attempt_number"] == 1
    assert row["type_icon_png"] is None
    with reopened.database.connect() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == LATEST_VERSION
        assert "display_name" in [row["name"] for row in connection.execute("PRAGMA table_info(attachments)")]
    assert not journal.exists()


def test_demo_is_optional_and_removable(services, client):
    assert not services.demo.exists()


def test_support_password_uses_windows_vault_and_stays_out_of_exports(services, client, tmp_path):
    from uuid import uuid4

    service = services.clients
    if not service.credentials.available:
        pytest.skip("Windows Credential Manager is required.")
    key = service.credential_key(client)
    secret = f"Test only {uuid4().hex} Ω"
    try:
        assert not service.has_support_password(client)
        service.set_support_password(client, secret)
        assert service.has_support_password(client) and service.support_password(client) == secret
        export = tmp_path / "clients.csv"
        services.csv.export_clients(export)
        assert secret not in export.read_text(encoding="utf-8-sig")
        with ZipFile(services.backups.create(tmp_path / "snapshot.zip")) as archive:
            database = archive.read(DATABASE_ENTRY)
        assert secret.encode("utf-8") not in database and secret.encode("utf-16-le") not in database
        service.remove_support_password(client)
        assert service.support_password(client) is None
        service.set_support_password(client, secret)
        service.delete(client)
        assert not service.credentials.contains(key)
        reused = service.save(ClientInput("Another client", "Japan"))
        assert service.credential_key(reused) != key and not service.has_support_password(reused)
    finally:
        service.credentials.delete(key)
    assert services.demo.load() >= 50
    rows, total = services.clients.search("Avery Morgan")
    assert total == 1 and services.clients.search()[1] == 5
    da = next(row["id"] for row in services.catalog.list("type") if row["name"] == "DA")
    assert services.history.list(rows[0]["id"], HistoryFilter(test_type_id=da))[1] >= 25
    assert services.attachments.list(rows[0]["id"])
    assert services.demo.remove() == 4
    assert services.clients.get(client) and services.clients.search()[1] == 1
    assert not services.demo.exists()
