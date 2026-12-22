"""Tests for the simulated printers, together with RabbitMQ."""

import asyncio

from app.config import settings
from app.main import app
from app.messaging.commands import printer_queue_name
from simulator.printer import run_printer

PRINTER = {"name": "Printer-01", "model": "Prusa MK4", "material": "PLA"}
JOB = {"name": "Phone stand", "material": "PLA", "estimated_minutes": 90, "filament_g": 45}


async def run_printer_briefly() -> int:
    """Run printer 1 for half a second. Returns how many messages are left in its queue."""
    printer = asyncio.create_task(run_printer(app.state.rabbitmq, 1))
    await asyncio.sleep(0.5)
    assert not printer.done()  # it must keep waiting for the next job, not crash
    printer.cancel()
    await asyncio.wait([printer])
    async with app.state.rabbitmq.channel() as channel:
        queue = await channel.declare_queue(printer_queue_name(1), durable=True)
        return queue.declaration_result.message_count


def dispatch_one_job(client) -> None:
    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB)
    client.post("/dispatch")


def test_printed_job_leaves_the_queue(client, monkeypatch):
    monkeypatch.setattr(settings, "simulator_seconds_per_minute", 0)
    dispatch_one_job(client)

    assert client.portal.call(run_printer_briefly) == 0


def test_job_stays_in_the_queue_if_the_printer_stops_before_the_end(client, monkeypatch):
    monkeypatch.setattr(settings, "simulator_seconds_per_minute", 1)  # 90 seconds
    dispatch_one_job(client)

    assert client.portal.call(run_printer_briefly) == 1
