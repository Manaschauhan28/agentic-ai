from fastapi.testclient import TestClient
from app import app

def test_run_endpoint():
    with TestClient(app) as c:
        r = c.post("/run", json={"user_id": "u1", "text": "an ambiguous edit"})
        assert r.status_code == 200 and r.json()["result"] == "queued_for_review"

def test_validation_rejects_empty():
    with TestClient(app) as c:
        assert c.post("/run", json={"user_id": "u1", "text": ""}).status_code == 422
