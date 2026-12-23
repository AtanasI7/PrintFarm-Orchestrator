"""Adds demo data, 5 printers and 20 queued jobs:  python -m app.seed

It only adds. It never changes or deletes what is already in the database.
"""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.postgres import SessionLocal, engine
from app.models import Material, Printer, PrintJob

PLA, PETG, ABS = Material.PLA, Material.PETG, Material.ABS

# name, model, material, filament in grams
PRINTERS = [
    ("Prusa-01", "Prusa MK4", PLA, 1000),
    ("Prusa-02", "Prusa MK4", PETG, 1000),
    ("Bambu-01", "Bambu Lab P1S", PLA, 200),  # almost empty, gets only small jobs
    ("Bambu-02", "Bambu Lab P1S", PETG, 750),
    ("Voron-01", "Voron 2.4", ABS, 1000),
]

# name, material, minutes, filament in grams, priority from 1 (low) to 5 (urgent)
JOBS = [
    ("Phone stand", PLA, 20, 45, 2),
    ("Sensor case", PETG, 25, 60, 3),
    ("Cable clip", PLA, 10, 8, 1),
    ("Drone frame", ABS, 40, 180, 4),
    ("Plant pot", PLA, 45, 220, 1),
    ("Wall hook", PETG, 15, 25, 2),
    ("Gear wheel", ABS, 20, 35, 5),
    ("Desk organizer", PLA, 60, 310, 2),
    ("Bottle holder", PETG, 35, 140, 1),
    ("Keychain", PLA, 10, 5, 1),
    ("Raspberry Pi case", PLA, 30, 70, 4),
    ("Fan cover", ABS, 25, 55, 3),
    ("Door stop", PETG, 20, 50, 1),
    ("Chess set", PLA, 50, 160, 2),
    ("Camera mount", PETG, 25, 65, 5),
    ("Lamp shade", PLA, 55, 240, 3),
    ("Tool holder", PETG, 40, 190, 2),
    ("Headphone stand", PLA, 45, 180, 3),
    ("Car phone mount", ABS, 30, 75, 2),
    ("Spare knob", PLA, 10, 12, 5),
]


async def add_demo_data(session: AsyncSession) -> bool:
    """Save the printers and the jobs. Returns False if the demo printers are already there."""
    names = [name for name, *_ in PRINTERS]
    if await session.scalar(select(Printer.id).where(Printer.name.in_(names)).limit(1)):
        return False

    for name, model, material, filament in PRINTERS:
        session.add(
            Printer(name=name, model=model, material=material, filament_remaining_g=filament)
        )
    for name, material, minutes, filament, priority in JOBS:
        session.add(
            PrintJob(
                name=name,
                material=material,
                estimated_minutes=minutes,
                filament_g=filament,
                priority=priority,
            )
        )
    await session.commit()  # everything or nothing
    return True


async def main() -> None:
    async with SessionLocal() as session:
        if await add_demo_data(session):
            print(f"Added {len(PRINTERS)} printers and {len(JOBS)} jobs.")
        else:
            print("The demo printers are already there, nothing was added.")
        # All printers, not only the new ones: the dispatcher can give a job to any of them.
        ids = await session.scalars(select(Printer.id).order_by(Printer.id))
        print("Start the simulator with:  python -m simulator", *ids)
    await engine.dispose()  # close the connections before the program ends


if __name__ == "__main__":
    asyncio.run(main())
