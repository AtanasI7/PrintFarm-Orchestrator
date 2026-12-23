"""Tests for the automatic dispatch and its switch."""

import time

PRINTER = {"name": "Printer-01", "model": "Prusa MK4", "material": "PLA"}
JOB = {"name": "Phone stand", "material": "PLA", "estimated_minutes": 90, "filament_g": 45}


def add_printer_and_job(client) -> None:
    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB)


def job_status(client) -> str:
    return client.get("/jobs/1").json()["status"]


def wait_until_assigned(client) -> None:
    for _ in range(50):  # at most 5 seconds
        if job_status(client) == "assigned":
            return
        time.sleep(0.1)
    raise AssertionError("The job was not assigned")


def test_auto_dispatch_is_off_by_default(client):
    add_printer_and_job(client)
    time.sleep(0.3)  # enough for several rounds

    assert client.get("/dispatch/auto").json() == {"enabled": False}
    assert job_status(client) == "queued"


def test_auto_dispatch_assigns_new_jobs_by_itself(client):
    assert client.post("/dispatch/auto/start").json() == {"enabled": True}
    assert client.get("/dispatch/auto").json() == {"enabled": True}

    add_printer_and_job(client)

    wait_until_assigned(client)


def test_stopped_auto_dispatch_leaves_jobs_for_the_manual_one(client):
    client.post("/dispatch/auto/start")
    assert client.post("/dispatch/auto/stop").json() == {"enabled": False}
    time.sleep(0.3)  # a round that has already started can finish

    add_printer_and_job(client)
    time.sleep(0.3)
    assert job_status(client) == "queued"

    assert client.post("/dispatch").json()["assigned"] == [{"job_id": 1, "printer_id": 1}]


def test_auto_dispatch_continues_after_an_error(client, monkeypatch):
    calls = []

    async def broken_round(*args) -> None:
        calls.append(args)
        raise ConnectionError("The database is down")

    with monkeypatch.context() as patch:
        patch.setattr("app.services.auto_dispatch.run_dispatch_round", broken_round)
        client.post("/dispatch/auto/start")
        time.sleep(0.3)
        assert calls

    add_printer_and_job(client)
    wait_until_assigned(client)
