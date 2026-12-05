from app.database.connection import Database
from app.services.attachment_service import AttachmentService
from app.services.backup_service import BackupService, recover_interrupted_restore
from app.services.catalog_service import CatalogService
from app.services.client_service import ClientService
from app.services.csv_service import CsvService
from app.services.demo_service import DemoService
from app.services.history_service import HistoryService
from app.services.protection import ProtectionService


class Services:
    def __init__(self, paths):
        recover_interrupted_restore(paths)
        self.database = Database(paths)
        self.database.initialize()
        self.attachments = AttachmentService(self.database)
        self.clients = ClientService(self.database, self.attachments)
        self.catalog = CatalogService(self.database)
        self.protection = ProtectionService(self.catalog)
        self.history = HistoryService(self.database, self.attachments)
        self.backups = BackupService(self.database)
        self.csv = CsvService(self.database)
        self.demo = DemoService(self.clients)
