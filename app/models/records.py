from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ClientInput:
    full_name: str = ""
    country: str = ""
    gender: str = ""
    age: int | None = None
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin_url: str = ""
    anydesk_id: str = ""
    remote_support_reference: str = ""
    status: str = "Active"
    notes: str = ""
    google_remote: str = ""


@dataclass
class HistoryInput:
    test_type_id: int
    status_id: int
    test_date: str
    linkedin_url: str = ""
    notes: str = ""
    pdf: Path | None = None
    attachments: list[Path] = field(default_factory=list)
    title: str = ""


@dataclass(frozen=True)
class HistoryFilter:
    test_type_id: int | None = None
    status_id: int | None = None
    date_from: str = ""
    date_to: str = ""
    search: str = ""
