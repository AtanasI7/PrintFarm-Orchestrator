"""RabbitMQ connection, the same idea as app/db/postgres.py for PostgreSQL."""

from typing import Annotated

import aio_pika
from aio_pika.abc import AbstractRobustConnection
from fastapi import Depends, Request

from app.config import settings


async def connect_rabbitmq() -> AbstractRobustConnection:
    """Open the connection. "Robust" means it reconnects by itself if RabbitMQ restarts."""
    return await aio_pika.connect_robust(settings.rabbitmq_url)


def get_rabbitmq(request: Request) -> AbstractRobustConnection:
    """FastAPI dependency: gives an endpoint the one connection opened in app/main.py."""
    return request.app.state.rabbitmq


# An endpoint with "rabbitmq: RabbitDep" gets the connection from get_rabbitmq.
RabbitDep = Annotated[AbstractRobustConnection, Depends(get_rabbitmq)]
