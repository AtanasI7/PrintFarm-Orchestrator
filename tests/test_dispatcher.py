"""Tests for the dispatcher rules. They need no database: the objects exist only in memory."""

from datetime import UTC, datetime, timedelta

import pytest

from app.models import JobStatus, Material, Printer, PrinterStatus, PrintJob
from app.services.dispatcher import Assignment, assign_jobs, explain_unassigned

START = datetime(2026, 1, 1, tzinfo=UTC)


def make_printer(
    printer_id: int,
    material: Material = Material.PLA,
    filament: int = 1000,
    status: PrinterStatus = PrinterStatus.IDLE,
) -> Printer:
    return Printer(id=printer_id, material=material, filament_remaining_g=filament, status=status)


def make_job(
    job_id: int,
    material: Material = Material.PLA,
    filament: int = 50,
    priority: int = 0,
    minute: int = 0,
    status: JobStatus = JobStatus.QUEUED,
) -> PrintJob:
    """minute: how many minutes after START the job was created."""
    return PrintJob(
        id=job_id,
        material=material,
        filament_g=filament,
        priority=priority,
        created_at=START + timedelta(minutes=minute),
        status=status,
    )


def test_matching_job_and_printer():
    assert assign_jobs([make_job(1)], [make_printer(7)]) == [Assignment(job_id=1, printer_id=7)]


@pytest.mark.parametrize(
    ("jobs", "printers"), [([], []), ([make_job(1)], []), ([], [make_printer(1)])]
)
def test_nothing_to_assign(jobs, printers):
    assert assign_jobs(jobs, printers) == []


def test_material_must_match():
    assert assign_jobs([make_job(1, Material.ABS)], [make_printer(1, Material.PLA)]) == []


@pytest.mark.parametrize(("needed", "assigned"), [(99, True), (100, True), (101, False)])
def test_filament_must_be_enough(needed, assigned):
    result = assign_jobs([make_job(1, filament=needed)], [make_printer(1, filament=100)])

    assert bool(result) is assigned


@pytest.mark.parametrize("status", [s for s in PrinterStatus if s != PrinterStatus.IDLE])
def test_only_idle_printers_are_used(status):
    assert assign_jobs([make_job(1)], [make_printer(1, status=status)]) == []


@pytest.mark.parametrize("status", [s for s in JobStatus if s != JobStatus.QUEUED])
def test_only_queued_jobs_are_assigned(status):
    assert assign_jobs([make_job(1, status=status)], [make_printer(1)]) == []


def test_higher_priority_goes_first():
    jobs = [make_job(1, priority=0, minute=0), make_job(2, priority=5, minute=10)]

    assert assign_jobs(jobs, [make_printer(1)]) == [Assignment(job_id=2, printer_id=1)]


def test_older_job_goes_first_when_priority_is_equal():
    jobs = [make_job(1, minute=10), make_job(2, minute=0)]

    assert assign_jobs(jobs, [make_printer(1)]) == [Assignment(job_id=2, printer_id=1)]


def test_job_without_suitable_printer_does_not_block_the_next_one():
    jobs = [make_job(1, Material.ABS, priority=5), make_job(2, Material.PLA)]

    assert assign_jobs(jobs, [make_printer(1)]) == [Assignment(job_id=2, printer_id=1)]


def test_printer_with_least_sufficient_filament_is_chosen():
    printers = [
        make_printer(1, filament=1000),
        make_printer(2, filament=100),
        make_printer(3, filament=40),
    ]

    result = assign_jobs([make_job(1, filament=50)], printers)

    assert result == [Assignment(job_id=1, printer_id=2)]


def test_lowest_id_is_chosen_when_filament_is_equal():
    result = assign_jobs([make_job(1)], [make_printer(2), make_printer(1)])

    assert result == [Assignment(job_id=1, printer_id=1)]


def test_each_printer_gets_at_most_one_job():
    jobs = [make_job(1, minute=0), make_job(2, minute=1), make_job(3, minute=2)]

    result = assign_jobs(jobs, [make_printer(1), make_printer(2)])

    assert result == [
        Assignment(job_id=1, printer_id=1),
        Assignment(job_id=2, printer_id=2),
    ]


@pytest.mark.parametrize(
    ("all_printers", "free_printers", "reason"),
    [
        ([], [], "There is no printer with PLA"),
        (
            [make_printer(1, Material.ABS)],
            [make_printer(1, Material.ABS)],
            "There is no printer with PLA",
        ),
        (
            [make_printer(1), make_printer(2, Material.ABS)],
            [make_printer(2, Material.ABS)],
            "All printers with PLA are busy or not available",
        ),
        (
            [make_printer(1, filament=10)],
            [make_printer(1, filament=10)],
            "No free printer has enough PLA (the job needs 50 g)",
        ),
    ],
)
def test_reason_for_unassigned_job(all_printers, free_printers, reason):
    assert explain_unassigned(make_job(1), all_printers, free_printers) == reason
