"""Тесты REST API (запускаются, если установлены fastapi и httpx)."""
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from scheduler.api.app import create_app  # noqa: E402

DATA = {
    "rooms": "name,capacity\nА-101,10\nБ-201,10\n",
    "slots": "date,start,end\n2026-12-14,09:00,10:00\n2026-12-14,10:00,11:00\n",
    "teachers": "name,available\nИванов,*\nПетров,*\n",
    "exams": "subject,teachers,students\nБД,Иванов,Аня\nОС,Иванов,Борис\nСети,Петров,Аня\n",
}


def make_client(token=""):
    path = str(Path(tempfile.mkdtemp()) / "test.sqlite3")
    return TestClient(create_app(db_path=path, admin_token=token))


def loaded_client(token=""):
    client = make_client(token)
    headers = {"X-Admin-Token": token} if token else {}
    assert client.post("/api/import", json=DATA, headers=headers).status_code == 200
    return client, headers


def test_health():
    assert make_client().get("/api/health").json() == {"status": "ok"}


def test_import_errors_return_422():
    client = make_client()
    response = client.post("/api/import", json=dict(DATA, rooms="name,capacity\nА,0\n"))
    assert response.status_code == 422 and response.json()["errors"]


def test_generate_and_list_schedule():
    client, headers = loaded_client()
    result = client.post("/api/schedule/generate", headers=headers).json()
    assert result["complete"] and result["scheduled"] == 3
    assert len(client.get("/api/schedule").json()) == 3
    assert client.get("/api/conflicts").json() == []


def test_filter_by_teacher():
    client, headers = loaded_client()
    client.post("/api/schedule/generate", headers=headers)
    rows = client.get("/api/schedule", params={"teacher": "Петров"}).json()
    assert [r["Предмет"] for r in rows] == ["Сети"]


def test_move_with_conflict_requires_force():
    client, headers = loaded_client()
    client.post("/api/schedule/generate", headers=headers)
    rows = {r["Предмет"]: r for r in client.get("/api/schedule").json()}
    target = rows["Сети"]
    body = {"slot_id": target["slot_id"], "room_id": target["room_id"]}
    response = client.put(f"/api/schedule/{_exam_id(client, 'БД')}", json=body, headers=headers)
    assert response.status_code == 409
    forced = client.put(
        f"/api/schedule/{_exam_id(client, 'БД')}", json=dict(body, force=True), headers=headers
    )
    assert forced.status_code == 200 and forced.json()["forced"]
    assert client.get("/api/conflicts").json()


def _exam_id(client, subject):
    return {r["Предмет"]: r["exam_id"] for r in client.get("/api/schedule").json()}[subject]


def test_admin_token_is_required_for_changes():
    client = make_client(token="secret")
    assert client.post("/api/import", json=DATA).status_code == 401
    headers = {"X-Admin-Token": "secret"}
    assert client.post("/api/import", json=DATA, headers=headers).status_code == 200
    assert client.get("/api/health").status_code == 200


def test_exports():
    client, headers = loaded_client()
    client.post("/api/schedule/generate", headers=headers)
    csv_response = client.get("/api/export/csv")
    assert csv_response.status_code == 200
    assert "attachment" in csv_response.headers["content-disposition"]
    assert client.get("/api/export/xlsx").content[:2] == b"PK"


def test_pages_are_available():
    client, headers = loaded_client()
    client.post("/api/schedule/generate", headers=headers)
    assert client.get("/").status_code == 200
    assert "БД" in client.get("/schedule").text
