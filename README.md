# AccountPro

[![Windows tests](https://github.com/RajashekarRJ/AccountManager/actions/workflows/windows-tests.yml/badge.svg?branch=main)](https://github.com/RajashekarRJ/AccountManager/actions/workflows/windows-tests.yml)

AccountPro is a Windows desktop application for managing client profiles, test attempts, and local PDF documents. It uses PySide6, SQLite, and the Windows user's local data directory. Client and test history features work offline. PDF and LinkedIn actions use the Windows default applications.

![AccountPro Clients view showing a fictional client profile and its work history](docs/accountpro-screenshot.png)

## Run the Windows application

Build the executable using the [packaging instructions](#develop-and-package), then open `dist\AccountPro.exe` on 64-bit Windows. The executable requires no administrator privileges or separate Python installation. AccountPro opens an empty workspace on first run. To explore with sample data, go to **Settings → Data Management → Load Demo Data**.

- **Clients** contains search, country and archive filters, the client profile, and the Work History, Details, and Files tabs. Use the menu next to **Edit Client** to archive, restore, or permanently delete a client.
- **Edit Client** lets you choose or remove an avatar image and enter a Google Remote Desktop device name or support reference. Country flags appear in the client list and profile. Choose a suggested country name to identify its flag when an imported name is unfamiliar.
- **Details → Authorized Remote Support** lets you save, view, or remove a password or PIN for approved client support. ZIP backups include client avatars. Passwords stay in Windows Credential Manager and must be entered again when moving to another Windows account or computer.
- **Work History** stores each attempt separately. Give any attempt a title in **Add Record** or **Edit Record** to find it in search or see it in the CSV export. Attempt numbers are independent for each client and test type. Deleting an attempt leaves its number reserved. If you change a record's test type, it receives the next number for the destination type. The table sorts the full filtered result before pagination.
- **Files** manages the resume, other client documents, and test PDFs. AccountPro copies PDFs into its managed folders and keeps the original source filename. Renaming changes the name shown in the app.
- **Settings** manages test types, statuses, data, and appearance. Archiving a test type or status preserves references in past records. A disabled option must be enabled before using it for a new record.
- **Dark mode** in the sidebar switches themes immediately and saves your choice. Choose **System** under **Settings → Appearance** to follow the Windows theme.
- **Auto-lock** covers the workspace after AccountPro has been out of focus for the selected delay. Configure a separate PIN under **Settings → Appearance → Auto-lock**. With auto-lock enabled, AccountPro also requires the PIN at startup.
- **Site icons** appear in the Work History test-type column. Hover over an icon to see its test type. Edit a test type under **Settings → Test Types** to choose a local icon.
- **Windows notification area** keeps AccountPro available when minimized or closed. Click its tray icon or press **Ctrl+Alt+F10** to show or hide the app. To change or disable the shortcut, use **Settings → Appearance → Windows Tray and Shortcut**. Choose **Quit AccountPro** from the tray menu to exit.
- **Demo Data** adds four fictional clients, 56 attempts on the default catalog, and sample PDFs. Removing demo data permanently deletes the demo clients and any records or files attached to them.

## Data location and backups

AccountPro stores its files under `%LOCALAPPDATA%\AccountPro` with the standard Windows permissions for the current user profile.

```text
AccountPro/
  database/accountpro.db
  attachments/resumes/
  attachments/tests/
  attachments/documents/
  backups/
  logs/
  config/
```

The SQLite database contains profiles, avatars, metadata, history, and preferences. It is created and migrated on startup. Moving the executable or replacing it with an update uses the same data folder. Keep one instance open per data folder.

Use **Settings → Data Management** to create and restore ZIP backups. Backups contain the database, preferences, and all PDFs referenced by the database. Restoring replaces the current data and documents with the backup contents. Keep backups in a location suitable for personal data. The AnyDesk field and authorized support reference are identifying information for approved support sessions. Store ticket or approval identifiers in the reference field.

## CSV import and export

Import a UTF-8 CSV with a header row and at least `full_name` and `country`. The other supported input columns are `gender`, `age`, `email`, `phone`, `location`, `linkedin_url`, `anydesk_id`, `google_remote`, `remote_support_reference`, `status`, and `notes`. A client export can be re-imported with its timestamps and archive state.

```csv
full_name,country,email,location,status
Avery Example,Canada,avery@example.com,Vancouver,Active
```

Imports skip duplicates matched by email or by name and country. An invalid row cancels the import and reports the row number. The work history export includes test names, attempt numbers, status, scores, PDF display names, URLs, notes, and dates. Use ZIP backups to transfer the database and PDF files together.

## Develop and package

[![Windows package](https://github.com/RajashekarRJ/AccountManager/actions/workflows/windows-package.yml/badge.svg?branch=main)](https://github.com/RajashekarRJ/AccountManager/actions/workflows/windows-package.yml)

On Windows, run the following using Python 3.12 or a Python 3.12 installation managed by uv.

```bat
build.bat
```

The build creates or uses `.venv-accountpro`, installs dependencies, runs pytest, and builds the windowed single-file executable. PyInstaller bundles Python, the Qt libraries and plugins, QSS themes, Lucide SVGs, and the application icon. The build prints the full executable path on success.

To run the source or tests in the build environment, use the commands below.

```bat
.venv-accountpro\Scripts\python.exe main.py
.venv-accountpro\Scripts\python.exe -m pytest -q
```

If you wish to keep development data isolated from a regular installation, set `LOCALAPPDATA` to a separate directory for the development process. The tests use temporary data directories.

- `app/database` owns the schema, transactional connections, migrations, and queries.
- `app/services` contains validation, persistence workflows, document storage, CSV, and backups.
- `app/ui` contains the Qt pages, widgets, background operations, and dialogs.
- `resources` contains the icons and styles. The Lucide license is in `resources/icons/LICENSE.txt`.
- The bundled country flags are from [flag-icons](https://github.com/lipis/flag-icons). Its license is in `resources/flags/LICENSE.txt`.
- The bundled site icons identify their corresponding test platforms. [DataAnnotation](https://www.dataannotation.tech/) · [Handshake](https://joinhandshake.com/) · [AfterQuery](https://www.afterquery.com/) · [Outlier](https://outlier.ai/) · [Mercor](https://www.mercor.com/)
