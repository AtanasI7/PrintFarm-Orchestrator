"""Starts the consumer, a separate program from the API:  python -m consumer"""

import asyncio
import logging

from app.messaging.rabbitmq import connect_rabbitmq
from consumer.events import run_consumer


async def main() -> None:
    async with await connect_rabbitmq() as rabbitmq:
        await run_consumer(rabbitmq)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:  # Ctrl+C
        print("Consumer stopped")
