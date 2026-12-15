import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.services.store import REQUIRED_FILES

DATA_DIR = get_settings().data_dir
if not all((DATA_DIR / f).exists() for f in REQUIRED_FILES):
    pytest.skip(f"artifacts not built in {DATA_DIR} (run python ml/build_all.py)", allow_module_level=True)

BHA = "P469502"          # Paula's Choice Skin Perfecting 2% BHA Liquid Exfoliant
RETINOL = "P443842"      # The INKEY List Retinol Anti-Aging Serum


@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def store(client):
    return client.app.state.store
