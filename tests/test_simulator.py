"""Tests for the simulated printers, together with RabbitMQ."""

import asyncio

from app.config import settings
from app.main import app
from app.messaging.commands import printer_queue_name
from app.messaging.events import PrinterEvent, Telemetry, events_queue_name, telemetry_queue_name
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


async def read_telemetry() -> list[Telemetry]:
    measurements = []
    async with app.state.rabbitmq.channel() as channel:
        queue = await channel.get_queue(telemetry_queue_name())
        while message := await queue.get(no_ack=True, fail=False):
            measurements.append(Telemetry.model_validate_json(message.body))
    return measurements


async def read_events() -> list[PrinterEvent]:
    events = []
    async with app.state.rabbitmq.channel() as channel:
        queue = await channel.get_queue(events_queue_name())
        while message := await queue.get(no_ack=True, fail=False):  # None = the queue is empty
            events.append(PrinterEvent.model_validate_json(message.body))
    return events


def dispatch_one_job(client) -> None:
    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB)
    client.post("/dispatch")


def test_good_print_leaves_the_queue_and_sends_events(client, monkeypatch):
    monkeypatch.setattr(settings, "simulator_seconds_per_minute", 0)
    monkeypatch.setattr(settings, "simulator_failure_rate", 0)
    dispatch_one_job(client)

    assert client.portal.call(run_printer_briefly) == 0
    events = client.portal.call(read_events)
    assert [(event.type, event.percent) for event in events] == [
        ("started", 0),
        ("progress", 25),
        ("progress", 50),
        ("progress", 75),
        ("completed", 100),
    ]
    assert all(event.printer_id == 1 and event.job_id == 1 for event in events)


def test_failed_print_leaves_the_queue_and_says_why(client, monkeypatch):
    monkeypatch.setattr(settings, "simulator_seconds_per_minute", 0)
    monkeypatch.setattr(settings, "simulator_failure_rate", 1)
    dispatch_one_job(client)

    assert client.portal.call(run_printer_briefly) == 0
    events = client.portal.call(read_events)
    assert events[0].type == "started"
    assert events[-1].type == "failed"
    assert events[-1].error is not None
    assert "completed" not in [event.type for event in events]


def test_job_stays_in_the_queue_if_the_printer_stops_before_the_end(client, monkeypatch):
    monkeypatch.setattr(settings, "simulator_seconds_per_minute", 1)  # 90 seconds
    dispatch_one_job(client)

    assert client.portal.call(run_printer_briefly) == 1


def test_printer_sends_telemetry_during_the_print(client, monkeypatch):
    # The whole print takes 0.2 seconds, with a measurement every 0.02 seconds.
    monkeypatch.setattr(settings, "simulator_seconds_per_minute", 0.2 / JOB["estimated_minutes"])
    monkeypatch.setattr(settings, "simulator_failure_rate", 0)
    monkeypatch.setattr("simulator.printer.TELEMETRY_SECONDS", 0.02)
    dispatch_one_job(client)

    assert client.portal.call(run_printer_briefly) == 0
    measurements = client.portal.call(read_telemetry)
    progress = [measurement.progress for measurement in measurements]
    assert len(measurements) > 4  # more than one in each quarter
    assert progress[0] == 0
    assert progress == sorted(progress)  # only goes up
    assert progress[-1] < 100
    assert all(m.printer_id == 1 and m.job_id == 1 for m in measurements)
    assert all(213 <= m.nozzle_temp <= 217 and 59 <= m.bed_temp <= 61 for m in measurements)
