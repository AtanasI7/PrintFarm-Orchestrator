"""Tests for the demo data."""

from app.db.postgres import SessionLocal
from app.models import Printer, PrintJob
from app.seed import add_demo_data
from app.services.dispatcher import can_print


def seed(client) -> bool:
    async def run() -> bool:
        async with SessionLocal() as session:
            return await add_demo_data(session)

    return client.portal.call(run)


def test_seed_adds_5_printers_and_20_jobs_only_once(client):
    assert seed(client) is True
    assert seed(client) is False  # the second time it adds nothing

    stats = client.get("/stats").json()
    assert stats["printers"]["idle"] == stats["printers_total"] == 5
    assert stats["jobs"]["queued"] == stats["jobs_total"] == 20


def test_every_demo_job_has_a_suitable_printer(client):
    seed(client)
    printers = [Printer(**printer) for printer in client.get("/printers").json()]
    jobs = [PrintJob(**job) for job in client.get("/jobs").json()]

    assert [job.name for job in jobs if not any(can_print(p, job) for p in printers)] == []
