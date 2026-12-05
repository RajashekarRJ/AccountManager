from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.database.repositories import clients
from app.models.records import ClientInput, HistoryInput
from app.services.client_service import ClientService
from app.services.history_service import HistoryService
from app.utils.validation import ValidationError

DEMO_CLIENTS = (
    ("Avery Morgan", "United States", "Female", 31, "Portland, Oregon", "+1 503 555 0142", "Active"),
    ("Jordan Ellis", "United Kingdom", "Male", 28, "London, England", "+44 20 7946 0958", "Active"),
    ("Maya Chen", "Canada", "Female", 33, "Vancouver, British Columbia", "+1 604 555 0167", "Active"),
    ("Noah Rivera", "Australia", "Male", 29, "Melbourne, Victoria", "+61 3 5550 0136", "Inactive"),
)


def example_pdf(path, title):
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({
            NameObject("/F1"): DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }),
        }),
    })
    content = DecodedStreamObject()
    content.set_data(
        f"BT /F1 22 Tf 64 700 Td ({title}) Tj 0 -36 Td /F1 12 Tf "
        "(AccountPro fictional demonstration document) Tj ET".encode("ascii")
    )
    page[NameObject("/Contents")] = content
    writer.write(path)
    return path


class DemoService:
    def __init__(self, clients_service):
        self.clients = clients_service
        self.attachments = clients_service.attachments

    def exists(self):
        with self.attachments.database.connect() as connection:
            return connection.execute("SELECT 1 FROM demo_clients LIMIT 1").fetchone() is not None

    def load(self):
        with TemporaryDirectory(prefix="accountpro-demo-") as folder, self.attachments.change() as change:
            root = Path(folder)
            db = change.connection
            if db.execute("SELECT 1 FROM demo_clients LIMIT 1").fetchone():
                raise ValidationError("Demo data is already loaded.")
            types = db.execute("SELECT id, name FROM test_types WHERE is_active=1 AND archived_at IS NULL ORDER BY display_order, id").fetchall()
            statuses = db.execute("SELECT id, name FROM test_statuses WHERE is_active=1 AND archived_at IS NULL ORDER BY id").fetchall()
            if not types or not statuses:
                raise ValidationError("Enable at least one test type and status before loading demo data.")
            main_type = next((row for row in types if row["name"] == "DA"), types[0])
            baseline = date.today()
            total = 0
            for index, (name, country, gender, age, location, phone, status) in enumerate(DEMO_CLIENTS):
                slug = name.lower().replace(" ", ".")
                client_id = clients.save(db, ClientInput(
                    full_name=name, country=country, gender=gender, age=age,
                    email=slug + "@example.com", phone=phone, location=location,
                    linkedin_url="https://www.linkedin.com/in/accountpro-demo-" + slug.replace(".", "-"),
                    status=status, notes="Fictional AccountPro demonstration profile.",
                    remote_support_reference="DEMO-SUPPORT-001" if index == 0 else "",
                ))
                db.execute("INSERT INTO demo_clients(client_id) VALUES (?)", (client_id,))
                if index == 0:
                    change.add(client_id, example_pdf(root / "Avery_Morgan_Resume.pdf", "Sample resume"), "Resume")
                count = 38 if index == 0 else 6
                for number in range(count):
                    kind = main_type if index == 0 and (number < 22 or number in (33, 36, 37)) else types[number % len(types)]
                    status_row = statuses[(number * 5 + index) % len(statuses)]
                    pdf = None
                    if index == 0 and number >= 32:
                        pdf = example_pdf(root / f"Test_{number + 1}.pdf", "Sample test record")
                    HistoryService.save_in(change, client_id, HistoryInput(
                        kind["id"], status_row["id"], (baseline - timedelta(days=count - number - 1 + index)).isoformat(),
                        linkedin_url="https://www.linkedin.com/in/accountpro-demo-" + slug.replace(".", "-"),
                        notes=("Reviewed results", "Follow-up scheduled", "Recorded from client report", "")[number % 4],
                        pdf=pdf,
                    ))
                    total += 1
            return total

    def remove(self):
        with self.attachments.database.lock:
            with self.attachments.change() as change:
                rows = change.connection.execute("SELECT client_id FROM demo_clients").fetchall()
                keys = [ClientService.delete_in(change, row[0]) for row in rows]
            self.clients.remove_deleted_credentials(keys)
        return len(rows)
