import pytest

from app.db.postgres import SessionLocal
from app.models import PrintJob

PRINTER = {"name": "Printer-01", "model": "Prusa MK4", "material": "PLA"}


def test_create_and_get_printer(client):
    created = client.post("/printers", json=PRINTER)

    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "idle"
    assert body["filament_remaining_g"] == 1000
    assert client.get(f"/printers/{body['id']}").json() == body


def test_duplicate_name_returns_409(client):
    client.post("/printers", json=PRINTER)

    assert client.post("/printers", json=PRINTER).status_code == 409


def test_bad_data_returns_422(client):
    assert client.post("/printers", json=PRINTER | {"material": "WOOD"}).status_code == 422


@pytest.mark.parametrize("method", ["GET", "PATCH", "DELETE"])
def test_missing_printer_returns_404(client, method):
    body = {} if method == "PATCH" else None

    assert client.request(method, "/printers/1", json=body).status_code == 404


def test_list_uses_limit_and_offset(client):
    for number in (1, 2, 3):
        client.post("/printers", json=PRINTER | {"name": f"P{number}"})

    page = client.get("/printers", params={"limit": 1, "offset": 1}).json()

    assert [printer["name"] for printer in page] == ["P2"]


def test_update_changes_only_sent_fields(client):
    created = client.post("/printers", json=PRINTER).json()

    updated = client.patch("/printers/1", json={"status": "offline"})

    assert updated.status_code == 200
    assert client.get("/printers/1").json() == created | {"status": "offline"}


def test_delete_printer(client):
    client.post("/printers", json=PRINTER)

    assert client.delete("/printers/1").status_code == 204
    assert client.get("/printers/1").status_code == 404


def test_printer_with_jobs_cannot_be_deleted(client):
    client.post("/printers", json=PRINTER)

    # The API cannot assign a job to a printer yet, so write directly to the database.
    async def add_job() -> None:
        async with SessionLocal() as session:
            session.add(
                PrintJob(
                    name="Stand", material="PLA", estimated_minutes=1, filament_g=1, printer_id=1
                )
            )
            await session.commit()

    client.portal.call(add_job)

    assert client.delete("/printers/1").status_code == 409
    assert client.get("/jobs/1").json()["printer_id"] == 1
