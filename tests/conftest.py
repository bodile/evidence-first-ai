import pytest
from fastapi.testclient import TestClient

from evidence_first.api import create_app
from evidence_first.index import Index
from evidence_first.ingest import load_corpus


@pytest.fixture(scope="session")
def index():
    search_index = Index(load_corpus())
    try:
        yield search_index
    finally:
        search_index.close()


@pytest.fixture
def client(index):
    with TestClient(create_app(index)) as test_client:
        yield test_client
