import pytest
from fastapi.testclient import TestClient

from dispute_triage.api import create_app
from dispute_triage.config import Settings
from tests.test_agent import Script, answer


@pytest.fixture
def client(tmp_path):
    settings = Settings(database_url=f"sqlite+aiosqlite:///{tmp_path}/test.db")
    script = Script(answer("not_received", "tx-106"))
    with TestClient(create_app(settings, script.model)) as client:
        yield client


def test_dispute_is_saved_and_can_be_read_back(client):
    created = client.post("/disputes", json={"customer_id": "anna", "message": "No jacket"})
    assert created.status_code == 201
    body = created.json()
    assert body["next_step"] == "open_dispute"
    assert body["reply"].startswith("We have opened a dispute")
    assert client.get(f"/disputes/{body['id']}").json() == body


def test_unknown_dispute(client):
    assert client.get("/disputes/99").status_code == 404


def test_empty_message_is_refused(client):
    response = client.post("/disputes", json={"customer_id": "anna", "message": ""})
    assert response.status_code == 422
