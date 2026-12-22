"""Starts the simulator, a separate program from the API.

Example, for the printers with id 1 and 2:  python -m simulator 1 2
"""

import argparse
import asyncio
import logging

from app.messaging.rabbitmq import connect_rabbitmq
from simulator.printer import run_printer


async def main(printer_ids: set[int]) -> None:
    async with await connect_rabbitmq() as rabbitmq:
        # All printers work at the same time, each one in its own task.
        async with asyncio.TaskGroup() as tasks:
            for printer_id in printer_ids:
                tasks.create_task(run_printer(rabbitmq, printer_id))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    parser = argparse.ArgumentParser(description="Simulated 3D printers")
    parser.add_argument("printer_ids", nargs="+", type=int, help="ids of the printers to play")
    try:
        asyncio.run(main(set(parser.parse_args().printer_ids)))
    except KeyboardInterrupt:  # Ctrl+C
        print("Simulator stopped")
