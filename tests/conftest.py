import os
import sys

import pytest

from app.config import Paths
from app.models.records import ClientInput
from app.services.context import Services
from app.services.demo_service import example_pdf

if sys.platform != "win32":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def services(tmp_path):
    return Services(Paths(tmp_path / "AccountPro"))


@pytest.fixture
def client(services):
    return services.clients.save(ClientInput(
        full_name="Zoë Fiction", country="Japan", age=35, email="zoe@example.com",
        location="Tokyo", phone="+81 (3) 5555-0123", gender="Female",
        remote_support_reference="APPROVAL-01",
    ))


@pytest.fixture
def catalogs(services):
    return ({row["name"]: row["id"] for row in services.catalog.list("type")},
            {row["name"]: row["id"] for row in services.catalog.list("status")})


@pytest.fixture
def pdf(tmp_path):
    return example_pdf(tmp_path / "example.pdf", "Example test result")
